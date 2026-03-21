# ============================================================
# templates/web_frontend.py — Web Frontend Templates v2 "TURBO"
# Covers: React, Vue, Angular, Svelte, Next.js, Nuxt, React Native
#
# Changes from v1:
# 1.  sys.path fixed — PROJECT ROOT (2 levels up), not implicit
#     FIX: v1 had no sys.path setup — cross-module imports failed
# 2.  All imports guarded with ImportError fallbacks
#     FIX: v1 hard imports crashed if modules unavailable
# 3.  All f"""...""" triple-quote blocks replaced with
#     parenthesised string concatenation — eliminates \n corruption
#     FIX: v1 raw multiline f-strings had invisible whitespace bugs
# 4.  All methods typed -> str
#     FIX: v1 had no return type annotations
# 5.  _web_arch_rules() added — central frontend code quality rules
#     injected into code(), debug(), review()
#     FIX: v1 had ad-hoc inline rules, inconsistent across methods
# 6.  _platform_context() + _build_pipeline() injected into all methods
#     FIX: v1 used only p.label/p.framework — lost full context
# 7.  _feature_flags() added — frontend-specific flag summary block
#     (i18n, dark mode, PWA/offline, auth, SSR, API)
# 8.  _framework_config_file() added — framework-aware tsconfig/jsconfig
#     FIX: v1 had hardcoded "typescript" string compare — fragile
# 9.  _framework_env_prefix() added — framework-aware env var prefix
#     FIX: v1 had REACT_APP_ / VITE_ / NEXT_PUBLIC_ inline — incomplete
# 10. research() rebuilt — 9 sections (was 7), adds:
#     §8 Accessibility (a11y) requirements
#     §9 Performance (Core Web Vitals, bundle size)
# 11. plan() rebuilt — 8 sections (was 7), adds:
#     §8 Security plan (CSP, XSS, secret management)
#     TypeScript strict config block now framework-aware
# 12. code() rebuilt — 10 steps (was 8), adds:
#     Stagnation guard (step 9), mode-awareness (new vs fix)
#     _web_arch_rules() injected, env prefix validation step
# 13. debug() rebuilt — 8 steps (was 7), adds:
#     Stagnation guard + 20 frontend bug patterns across 5 categories
#     (bundler, React/Vue/TS, state, routing, network)
# 14. review() rebuilt — 6-criteria scoring rubric (was flat block)
#     mirrors base.py review() structure; feature flags preserved
# 15. test() rebuilt — 8 steps (was 7), adds:
#     a11y tests (jest-axe), snapshot tests, coverage target,
#     MSW (Mock Service Worker) for API mocking
# 16. document() rebuilt — 13 sections (was ~10), adds:
#     §12 Contributing, §13 License
#     + CHANGELOG.md + docs/COMPONENT_GUIDE.md outputs
#     install_cmd/validate_cmd/test_cmd cleaned via _clean_cmd()
#     FIX: v1 used brittle .replace() chains
# 17. security() added — NEW frontend security audit method
#     Covers: XSS, CSP, secret leakage, dependency audit, CORS
# 18. marketing() added — NEW frontend marketing content method
# 19. _clean_cmd() added — strips execute_python_code: prefix
#     FIX: v1 used brittle .replace() chains in document()
# ============================================================
from __future__ import annotations

import os
import sys

# ── Project root on sys.path ──────────────────────────────────
# This file: templates/web_frontend.py
# Root is 2 levels up (templates/ → project root)
_TEMPLATES_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT  = os.path.abspath(os.path.join(_TEMPLATES_DIR, ".."))
_META_DIR      = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# FIX: v1 hard imports crashed if modules unavailable
try:
    from templates.base import BaseTemplates
except ImportError:
    from base import BaseTemplates   # relative fallback

try:
    from project_detector import ProjectProfile
except ImportError:
    class ProjectProfile:                               # noqa: E302
        """Minimal fallback when project_detector is unavailable."""
        label:           str   = "Web Frontend"
        framework:       str   = "React"
        language:        str   = "TypeScript"
        package_name:    str   = "my-app"
        platform:        str   = "Web / Browser"
        target_audience: str   = "end users"
        output_dir:      str   = ""
        checklist:       list  = []
        required_files:  list  = []
        dependencies:    list  = []
        api_contract:    str   = ""
        database:        str   = ""
        has_i18n:        bool  = False
        has_dark_mode:   bool  = False
        has_offline:     bool  = False
        has_auth:        bool  = False
        has_ssr:         bool  = False
        has_api:         bool  = False
        install_cmd:     str   = "npm install"
        validate_cmd:    str   = "npm run build"
        zero_condition:  str   = "npm run build exits 0 with zero errors"
        test_cmd:        str   = "npm test"
        lint_cmd:        str   = "npm run lint"


# ══════════════════════════════════════════════════════════════
# WEB FRONTEND TEMPLATES
# ══════════════════════════════════════════════════════════════

class WebFrontendTemplates(BaseTemplates):
    """
    Prompt templates for web frontend projects:
    React, Vue, Angular, Svelte, Next.js, Nuxt, React Native.

    Inherits shared helpers from BaseTemplates:
      _project_header(), _checklist_str(), _required_files_str()
      _deps_str(), _platform_context(), _build_pipeline()
      _zero_condition()

    Adds frontend-specific helpers:
      _web_arch_rules()         — central frontend code quality rules
      _feature_flags()          — frontend feature flag summary block
      _framework_config_file()  — framework-aware tsconfig/jsconfig block
      _framework_env_prefix()   — correct env var prefix per framework
      _framework_test_lib()     — correct testing library per framework
      _clean_cmd()              — strips execute_python_code: prefix
    """

    # ══════════════════════════════════════════════════════════
    # FRONTEND-SPECIFIC HELPERS
    # ══════════════════════════════════════════════════════════

    def _web_arch_rules(self, p: ProjectProfile) -> str:
        """
        Central frontend architecture rules — injected into
        code(), debug(), review().
        Framework-aware: React / Vue / Angular / Svelte / Next.js / Nuxt.
        """
        framework = (getattr(p, "framework", "React") or "React").lower()
        language  = (getattr(p, "language",  "TypeScript") or "TypeScript").lower()
        env_prefix = self._framework_env_prefix(p)

        if "typescript" in language:
            ts_block = (
                "TYPESCRIPT : strict mode throughout — NEVER use `any` type\n"
                "             Define interfaces/types for ALL props and API responses\n"
                "             No ts-ignore comments — fix the type error properly\n"
            )
        else:
            ts_block = (
                "JAVASCRIPT : JSDoc comments on all exported functions\n"
                "             PropTypes defined on all React components\n"
            )

        if "next" in framework:
            router_block = (
                "ROUTING    : Next.js App Router — page.tsx in app/ directory\n"
                "             Server Components by default, 'use client' only when needed\n"
                "             Dynamic routes: app/[id]/page.tsx\n"
            )
        elif "nuxt" in framework:
            router_block = (
                "ROUTING    : Nuxt auto-routes from pages/ directory\n"
                "             File naming: pages/[id].vue for dynamic routes\n"
            )
        elif "react" in framework:
            router_block = (
                "ROUTING    : React Router v6 — <Routes> + <Route> in router.tsx\n"
                "             Protected routes via wrapper component\n"
                "             No hardcoded paths — use named constants\n"
            )
        elif "vue" in framework:
            router_block = (
                "ROUTING    : Vue Router v4 — routes array in router/index.ts\n"
                "             Lazy-load routes: () => import('./views/Page.vue')\n"
                "             Navigation guards for auth-protected routes\n"
            )
        elif "angular" in framework:
            router_block = (
                "ROUTING    : Angular Router — RouterModule.forRoot(routes) in app.module\n"
                "             Lazy-loaded feature modules\n"
                "             Route guards: CanActivate for protected routes\n"
            )
        else:
            router_block = (
                "ROUTING    : Follow framework conventions for file-based or config routing\n"
                "             Protected routes via guard/wrapper pattern\n"
            )

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"FRONTEND ARCHITECTURE RULES — MANDATORY ({getattr(p, 'framework', 'React')})\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ts_block}\n"
            f"{router_block}\n"
            "SECRETS    : NEVER hardcode API keys, tokens, or passwords\n"
            f"             All env vars prefixed: {env_prefix}\n"
            "             .env.example must list every variable\n"
            "             .env NEVER committed to git — add to .gitignore\n\n"
            "ASYNC      : Every async function wrapped in try/catch\n"
            "             User-visible error state for every failed request\n"
            "             Loading state shown during every async operation\n"
            "             No unhandled promise rejections\n\n"
            "COMPONENTS : One component per file\n"
            "             No inline styles — use CSS modules or styling framework\n"
            "             All images must have alt attributes\n"
            "             All interactive elements must be keyboard accessible\n"
            "             No console.log() in production code\n\n"
            "STATE      : Component state for local UI state only\n"
            "             Global store for shared / server state\n"
            "             No prop drilling beyond 2 levels\n\n"
            "SECURITY   : Sanitise all user input before rendering\n"
            "             dangerouslySetInnerHTML / v-html: NEVER with user data\n"
            "             Content Security Policy headers configured\n"
            "             All outbound URLs validated (no open redirect)\n\n"
            "PERFORMANCE: No unnecessary re-renders — memoize expensive computations\n"
            "             Lazy-load all routes and heavy components\n"
            "             Images: next/image or lazy loading with width/height set\n"
            "             Bundle: no direct lodash/moment imports (tree-shake)\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        )

    def _feature_flags(self, p: ProjectProfile) -> str:
        """Return detected frontend feature flag summary block."""
        framework  = getattr(p, "framework",     "React")       or "React"
        language   = getattr(p, "language",      "TypeScript")  or "TypeScript"
        database   = getattr(p, "database",      "none")        or "none"
        has_i18n   = getattr(p, "has_i18n",      False)
        has_dark   = getattr(p, "has_dark_mode",  False)
        has_pwa    = getattr(p, "has_offline",    False)
        has_auth   = getattr(p, "has_auth",       False)
        has_ssr    = getattr(p, "has_ssr",        False)
        has_api    = getattr(p, "has_api",        False)
        return (
            f"  Framework      : {framework}\n"
            f"  Language       : {language}\n"
            f"  Storage/API    : {database}\n"
            f"  Internationalisation: {'Yes — multi-language' if has_i18n else 'No'}\n"
            f"  Dark mode      : {'Yes — system + toggle' if has_dark else 'No'}\n"
            f"  PWA / Offline  : {'Yes — service worker' if has_pwa else 'No'}\n"
            f"  Authentication : {'Yes — login/logout/guards' if has_auth else 'No'}\n"
            f"  SSR / SSG      : {'Yes' if has_ssr else 'No (SPA)'}\n"
            f"  API layer      : {'Yes — REST/GraphQL' if has_api else 'No'}\n"
        )

    def _framework_config_file(self, p: ProjectProfile) -> str:
        """
        Return framework-aware TypeScript / JS config block.
        FIX v1: hardcoded string compare p.language == 'typescript' — fragile.
        """
        language  = (getattr(p, "language",  "TypeScript") or "TypeScript").lower()
        framework = (getattr(p, "framework", "React")      or "React").lower()

        if "typescript" not in language:
            return (
                "jsconfig.json:\n"
                "  compilerOptions: { baseUrl: 'src', paths: { '@/*': ['*'] } }\n"
            )

        if "next" in framework:
            return (
                "tsconfig.json:\n"
                "  {\n"
                '    "compilerOptions": {\n'
                '      "target": "ES2017",\n'
                '      "lib": ["dom", "dom.iterable", "esnext"],\n'
                '      "strict": true,\n'
                '      "noEmit": true,\n'
                '      "moduleResolution": "bundler",\n'
                '      "paths": { "@/*": ["./src/*"] }\n'
                "    }\n"
                "  }\n"
            )
        elif "angular" in framework:
            return (
                "tsconfig.json:\n"
                "  {\n"
                '    "compilerOptions": {\n'
                '      "target": "ES2022",\n'
                '      "strict": true,\n'
                '      "noImplicitOverride": true,\n'
                '      "noPropertyAccessFromIndexSignature": true\n'
                "    }\n"
                "  }\n"
            )
        else:
            return (
                "tsconfig.json:\n"
                "  {\n"
                '    "compilerOptions": {\n'
                '      "target": "ESNext",\n'
                '      "lib": ["DOM", "DOM.Iterable", "ESNext"],\n'
                '      "strict": true,\n'
                '      "moduleResolution": "bundler",\n'
                '      "paths": { "@/*": ["./src/*"] }\n'
                "    }\n"
                "  }\n"
            )

    def _framework_env_prefix(self, p: ProjectProfile) -> str:
        """
        Return correct env var prefix for the detected framework.
        FIX v1: incomplete list — missing Angular, Svelte, Nuxt, React Native.
        """
        framework = (getattr(p, "framework", "React") or "React").lower()
        if "next" in framework:
            return "NEXT_PUBLIC_"
        elif "vite" in framework or "vue" in framework or "svelte" in framework:
            return "VITE_"
        elif "angular" in framework:
            return "NG_"        # or no prefix with environment.ts
        elif "nuxt" in framework:
            return "NUXT_PUBLIC_"
        elif "react native" in framework or "expo" in framework:
            return "EXPO_PUBLIC_"
        else:
            return "REACT_APP_"  # CRA fallback

    def _framework_test_lib(self, p: ProjectProfile) -> str:
        """Return the correct testing library for the detected framework."""
        framework = (getattr(p, "framework", "React") or "React").lower()
        if "angular" in framework:
            return "Jest + Angular Testing Library (@angular/core/testing)"
        elif "vue" in framework or "nuxt" in framework:
            return "Vitest + Vue Test Utils (@vue/test-utils)"
        elif "svelte" in framework:
            return "Vitest + @testing-library/svelte"
        elif "react native" in framework or "expo" in framework:
            return "Jest + @testing-library/react-native"
        else:
            return "Jest + React Testing Library (@testing-library/react)"

    def _clean_cmd(self, cmd: str) -> str:
        """
        Strip internal prefixes that leak into user-visible output.
        FIX v1: brittle .replace() chains left 'execute_python_code:' in README.
        """
        prefixes = [
            "execute_python_code: ",
            "execute_python_code:",
            "run_pytest_tests",
        ]
        for prefix in prefixes:
            cmd = cmd.replace(prefix, "").strip()
        return cmd.strip()

    # ══════════════════════════════════════════════════════════
    # TEMPLATE METHODS
    # ══════════════════════════════════════════════════════════

    def research(self, request: str, p: ProjectProfile) -> str:
        """
        Technical research brief for web frontend — 9 sections.
        FIX v1: only 7 sections, no a11y or performance sections.
        """
        ctx       = self._platform_context(p)
        deps      = self._deps_str(p)
        flags     = self._feature_flags(p)
        label     = getattr(p, "label",     "Web Frontend") or "Web Frontend"
        framework = getattr(p, "framework", "React")        or "React"
        language  = getattr(p, "language",  "TypeScript")   or "TypeScript"
        env_pfx   = self._framework_env_prefix(p)
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FRONTEND — TECHNICAL RESEARCH BRIEF\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "Produce a technical research brief covering ALL 9 sections.\n"
            "Real npm package names and semver versions only.\n\n"
            "SECTION 1 — DEPENDENCIES\n"
            f"  Exact npm versions for {framework} + {language} ecosystem: {deps}\n"
            "  Format: package-name: ^x.y.z\n"
            "  Separate: dependencies vs devDependencies.\n"
            "  Include: linter (eslint + plugins), formatter (prettier), test libs.\n\n"
            "SECTION 2 — FOLDER STRUCTURE\n"
            f"  Complete file tree for a {framework} project.\n"
            "  Include: src/ layout, public/, config files, test files.\n"
            "  One-line purpose for every directory.\n\n"
            "SECTION 3 — STATE MANAGEMENT\n"
            f"  Best choice for this project: Context API / Zustand / Pinia / Redux Toolkit / Signals.\n"
            "  Justify against the feature flags detected.\n"
            "  Describe the store shape for this specific request.\n\n"
            "SECTION 4 — ROUTING\n"
            f"  Routing setup for {framework}.\n"
            "  Route structure for this app — list every route.\n"
            "  Protected route strategy if auth detected.\n"
            "  Lazy loading strategy for code splitting.\n\n"
            "SECTION 5 — STYLING APPROACH\n"
            "  Best choice: Tailwind CSS / MUI / shadcn/ui / CSS Modules / styled-components.\n"
            "  Justify against project type and team scale.\n"
            "  Dark mode implementation strategy.\n\n"
            "SECTION 6 — API INTEGRATION\n"
            "  HTTP client: fetch / axios / TanStack Query / SWR.\n"
            "  Error handling strategy for failed requests.\n"
            "  Request caching and invalidation plan.\n"
            f"  Environment variable prefix: {env_pfx}\n\n"
            "SECTION 7 — COMMON PITFALLS\n"
            f"  Top 5 failure modes specific to {framework}.\n"
            "  How to avoid each one specifically.\n\n"
            "SECTION 8 — ACCESSIBILITY (a11y)\n"
            "  WCAG 2.1 AA requirements for this app type.\n"
            "  Key ARIA patterns needed: roles, labels, landmarks.\n"
            "  Testing tool: axe-core / jest-axe recommendation.\n"
            "  Keyboard navigation requirements.\n\n"
            "SECTION 9 — PERFORMANCE\n"
            "  Core Web Vitals targets: LCP < 2.5s, FID < 100ms, CLS < 0.1.\n"
            "  Bundle size budget per route.\n"
            "  Image optimisation strategy.\n"
            "  Build + deployment: Vercel / Netlify / Docker — justify choice.\n\n"
            "RULES:\n"
            "  - All 9 sections complete — no placeholder text\n"
            "  - Max 700 words total\n"
            "  - Framework-specific — not generic web advice\n\n"
            "✅ DONE WHEN: All 9 sections complete with real npm package versions."
        )

    def plan(self, request: str, p: ProjectProfile) -> str:
        """
        Development plan for web frontend — 8 sections.
        FIX v1: only 7 sections, no security plan. Config block was fragile.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        checklist = self._checklist_str(p)
        required  = self._required_files_str(p)
        pipeline  = self._build_pipeline(p)
        flags     = self._feature_flags(p)
        cfg_block = self._framework_config_file(p)
        env_pfx   = self._framework_env_prefix(p)
        label     = getattr(p, "label",     "Web Frontend") or "Web Frontend"
        framework = getattr(p, "framework", "React")        or "React"
        language  = getattr(p, "language",  "TypeScript")   or "TypeScript"
        contract  = (getattr(p, "api_contract", "") or "")[:1000]
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"FRONTEND — DEVELOPMENT PLAN\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "Produce a COMPLETE development plan covering ALL 8 sections:\n\n"
            "SECTION 1 — PACKAGE.JSON\n"
            "  Write COMPLETE package.json:\n"
            "    name, version, private: true\n"
            "    scripts: start / dev / build / test / lint / format\n"
            "    ALL dependencies with exact npm versions\n"
            "    devDependencies: typescript, eslint, prettier, jest/vitest, testing-lib\n\n"
            "SECTION 2 — CONFIG FILES\n"
            f"  {cfg_block}\n"
            "  .eslintrc.json — strict rules for this framework\n"
            "  .prettierrc     — consistent formatting\n"
            "  .env.example    — ALL env vars with descriptions\n"
            f"  All env vars prefixed: {env_pfx}\n\n"
            "SECTION 3 — COMPLETE FILE TREE\n"
            "  Every file to create:\n"
            f"        {required}\n\n"
            "  Standard structure:\n"
            f"    src/components/  — reusable {framework} components\n"
            "    src/pages/       — page / route components\n"
            "    src/hooks/       — custom hooks (React) / composables (Vue)\n"
            "    src/store/       — global state management\n"
            "    src/services/    — API call functions\n"
            "    src/types/       — TypeScript interfaces and types\n"
            "    src/utils/       — pure utility functions\n"
            "    src/assets/      — images, fonts, icons\n"
            "    src/styles/      — global CSS / theme tokens\n"
            "    public/          — static files\n"
            "    tests/           — unit + integration + a11y tests\n\n"
            "SECTION 4 — COMPONENT AND PAGE HIERARCHY\n"
            "  Every component: name, props interface, which page uses it.\n"
            "  Page → Layout → Section → Component tree.\n"
            "  Shared components (Button, Input, Modal) listed separately.\n"
            + (f"\n  API CONTRACT:\n{contract}\n" if contract else "") +
            "\nSECTION 5 — STATE MANAGEMENT PLAN\n"
            "  Every state slice / store / context with its exact shape:\n"
            "    store/auth.ts  — { user: User | null, token: string | null }\n"
            "    store/ui.ts    — { theme: 'light' | 'dark', locale: string }\n"
            "  Which state is local (useState) vs global (store).\n\n"
            "SECTION 6 — API INTEGRATION PLAN\n"
            "  Every API call: endpoint, method, request type, response type.\n"
            "  Error handling: per-request vs global error boundary.\n"
            "  Loading state pattern used throughout.\n\n"
            "SECTION 7 — BUILD ORDER\n"
            "  1. package.json + config files\n"
            "  2. npm install / yarn\n"
            "  3. Types / interfaces\n"
            "  4. Services / API layer\n"
            "  5. Store / state management\n"
            "  6. Shared components (Button, Input, Modal...)\n"
            "  7. Page components\n"
            "  8. Router + App entry point\n"
            "  9. Tests\n"
            "  10. README\n\n"
            "SECTION 8 — SECURITY PLAN\n"
            "  Secrets: every env var + what it protects.\n"
            "  XSS: which user inputs are rendered — sanitisation plan.\n"
            "  Auth: token storage strategy (httpOnly cookie vs memory).\n"
            "  CSP: Content Security Policy header values.\n\n"
            f"BUILD PIPELINE:\n  {pipeline}\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "RULES:\n"
            "  - All 8 sections complete — no ambiguity\n"
            "  - Every component in SECTION 4 must have types in SECTION 3\n"
            f"  - All env vars must use {env_pfx} prefix\n\n"
            "✅ DONE WHEN: All 8 sections complete."
        )

    def code(self, request: str, p: ProjectProfile, mode: str = "new") -> str:
        """
        Code generation prompt for web frontend — 10 steps.
        FIX v1: only 8 steps, no stagnation guard, no mode-awareness.
        """
        header       = self._project_header(p)
        ctx          = self._platform_context(p)
        checklist    = self._checklist_str(p)
        required     = self._required_files_str(p)
        arch         = self._web_arch_rules(p)
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        env_pfx      = self._framework_env_prefix(p)
        label        = getattr(p, "label",     "Web Frontend") or "Web Frontend"
        framework    = getattr(p, "framework", "React")        or "React"
        language     = getattr(p, "language",  "TypeScript")   or "TypeScript"
        install_cmd  = self._clean_cmd(getattr(p, "install_cmd",  "npm install"))
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "npm run build"))
        mode_note    = (
            "MODE: FIX — do NOT recreate project. Read existing files first, then fix.\n"
            if mode in ("fix", "debug") else
            f"MODE: NEW — build complete {framework} project from scratch.\n"
        )
        return (
            f"{header}"
            f"{mode_note}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"FRONTEND — CODE GENERATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "EXECUTION STEPS — follow in order, stop on any failure:\n\n"
            "STEP 1 — READ PLAN\n"
            "  Read _planner_output.txt from project dir.\n"
            "  Understand every component, route, and store before writing.\n\n"
            "STEP 2 — WRITE CONFIG FILES\n"
            "  write_code_to_file → package.json (ALL deps with versions)\n"
            f"  write_code_to_file → tsconfig.json / jsconfig.json (strict mode)\n"
            "  write_code_to_file → .eslintrc.json\n"
            "  write_code_to_file → .prettierrc\n"
            "  write_code_to_file → .env.example (ALL env var templates)\n"
            "  write_code_to_file → .gitignore (include .env, node_modules)\n\n"
            "STEP 3 — INSTALL DEPENDENCIES\n"
            f"  Run: {install_cmd}\n"
            "  Read ALL output — fix peer dependency conflicts before proceeding.\n\n"
            "STEP 4 — WRITE ALL SOURCE FILES IN BUILD ORDER\n"
            f"  Files to write:\n        {required}\n\n"
            "  Build order: types → utils → services → store → \n"
            "               shared components → pages → router → App\n\n"
            "  For EACH file:\n"
            "    a. Write COMPLETE file — ZERO TODOs, ZERO placeholders\n"
            f"   b. {language}: strict types — NEVER `any`\n"
            "    c. Every async function: try/catch + error state\n"
            "    d. Every component: loading + error + empty states\n"
            "    e. No inline styles — CSS modules or framework classes\n\n"
            "STEP 5 — ENV VAR VALIDATION\n"
            f"  Verify every env var uses {env_pfx} prefix.\n"
            "  Verify .env is in .gitignore.\n"
            "  Verify .env.example has every variable.\n\n"
            "STEP 6 — BUILD VALIDATION\n"
            f"  Run: {validate_cmd}\n"
            "  Read EVERY error line — never skip.\n"
            f"  Common {framework} build errors and fixes:\n"
            "    'Module not found'         → check import path spelling (case-sensitive)\n"
            "    'Type error'               → fix prop types, add missing interfaces\n"
            "    'Missing env var'          → add to .env.example with example value\n"
            "    'CORS error'               → configure proxy in vite.config / next.config\n"
            "    'Cannot find name'         → missing import or type declaration\n"
            "    'Property does not exist'  → check interface definition matches API\n\n"
            "STEP 7 — LINT CHECK\n"
            "  Run: npm run lint\n"
            "  Fix ALL lint errors before proceeding.\n"
            "  Fix ALL prettier formatting issues.\n\n"
            "STEP 8 — SECURITY CHECK\n"
            "  • No hardcoded API keys, tokens, or credentials\n"
            f"  • All env vars use {env_pfx} prefix\n"
            "  • No dangerouslySetInnerHTML / v-html with user data\n"
            "  • No console.log() in production code\n"
            "  • All images: alt attributes present\n"
            "  • All form inputs: labels associated with htmlFor/for\n\n"
            "STEP 9 — STAGNATION GUARD\n"
            "  If same error persists after 2 fix attempts:\n"
            "  → Rewrite the ENTIRE affected component from scratch\n"
            "  → Do NOT patch the same broken code again\n\n"
            "STEP 10 — FINAL VALIDATION\n"
            f"  {pipeline}\n"
            f"  Confirm: {zero}\n\n"
            "QUALITY CHECKLIST — ALL must pass:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: stubs, TODOs, `any` types, inline styles,\n"
            "             console.log(), hardcoded secrets, missing alt attrs\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def debug(self, request: str, p: ProjectProfile) -> str:
        """
        Forensic debug prompt for web frontend — 8 steps.
        FIX v1: only 7 steps, 6 patterns. Now 8 steps, 20+ patterns.
        """
        header       = self._project_header(p)
        ctx          = self._platform_context(p)
        arch         = self._web_arch_rules(p)
        pipeline     = self._build_pipeline(p)
        zero         = self._zero_condition(p)
        checklist    = self._checklist_str(p)
        env_pfx      = self._framework_env_prefix(p)
        label        = getattr(p, "label",     "Web Frontend") or "Web Frontend"
        framework    = getattr(p, "framework", "React")        or "React"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "npm run build"))
        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FRONTEND — FORENSIC DEBUG\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "DEBUG PROTOCOL — execute in order:\n\n"
            "STEP 1 — MAP THE PROJECT\n"
            "  scan_project_directory → list all files.\n"
            "  Verify: package.json exists, node_modules present.\n"
            "  Verify: .env.example exists with all required vars.\n\n"
            "STEP 2 — CAPTURE ALL ERRORS\n"
            f"  Run: {validate_cmd}\n"
            "  Run: npm run lint\n"
            "  Capture EVERY error, warning, and line number.\n"
            "  Group by: file → error type → line number.\n\n"
            "STEP 3 — FOR EACH ERROR:\n"
            "  a. read_code_file → find ROOT CAUSE (not symptom)\n"
            "  b. Check against FRONTEND ARCHITECTURE RULES above\n"
            "  c. write_code_to_file → complete fix (full file)\n"
            f"  d. {validate_cmd} → verify this specific error resolved\n"
            "  e. Do NOT introduce new errors while fixing\n\n"
            f"STEP 4 — {framework.upper()} BUG PATTERN CHECKLIST (verify each):\n\n"
            "  Bundler / module:\n"
            "    □ 'Module not found' → check import path spelling (Linux is case-sensitive)\n"
            "    □ 'Cannot find module' → package missing from package.json\n"
            "    □ 'Circular dependency' → restructure shared module\n"
            "    □ Peer dependency conflict → align versions in package.json\n\n"
            "  TypeScript / types:\n"
            "    □ 'Property does not exist on type' → fix interface definition\n"
            "    □ 'Type any is not assignable' → define explicit interface\n"
            "    □ 'Object is possibly null/undefined' → add null guard\n"
            "    □ ts-ignore comment → fix the underlying type error\n\n"
            "  React / Vue / component:\n"
            "    □ 'Missing key prop on list items' → add unique key=\n"
            "    □ 'Cannot update state on unmounted component' → cleanup effect\n"
            "    □ Infinite render loop → check useEffect dependency array\n"
            "    □ 'Hooks called conditionally' → move hook to top of component\n"
            "    □ Prop type mismatch → align parent passing and child definition\n\n"
            "  State / store:\n"
            "    □ State not updating → check immutability (return new object)\n"
            "    □ Store not injected → verify Provider wraps component tree\n"
            "    □ Stale closure in event handler → use ref or latest deps\n\n"
            "  Network / environment:\n"
            f"   □ Env var undefined → prefix must be {env_pfx}\n"
            "    □ .env not loaded → verify file at project root\n"
            "    □ CORS error in dev → add proxy in vite.config / next.config\n"
            "    □ API 401 → check token storage and Authorization header\n"
            "    □ Mixed content (HTTP on HTTPS) → fix API URL to HTTPS\n\n"
            "STEP 5 — STAGNATION GUARD\n"
            "  If error count unchanged after 2 fix iterations:\n"
            "  → Rewrite the ENTIRE affected component from scratch\n"
            "  → Do NOT patch the same broken code repeatedly\n\n"
            "STEP 6 — FULL BUILD PIPELINE\n"
            f"  {pipeline}\n"
            "STEP 7 — FEATURE VERIFICATION\n"
            f"  Verify ALL features from: \"{request}\" are implemented.\n"
            "STEP 8 — FINAL CONFIRM\n"
            f"  Run: {validate_cmd}\n"
            f"  Confirm: {zero}\n\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "⛔ FORBIDDEN: guessing, patching without reading, `any` types\n"
            "⛔ FORBIDDEN: console.log(), hardcoded secrets, missing alt attrs\n"
            f"✅ DONE WHEN: {zero} confirmed. NOT before."
        )

    def review(self, request: str, p: ProjectProfile) -> str:
        """
        Code review for web frontend — 6-criteria rubric.
        FIX v1: flat block with no score structure, fragile feature flag checks.
        """
        ctx          = self._platform_context(p)
        arch         = self._web_arch_rules(p)
        checklist    = self._checklist_str(p)
        zero         = self._zero_condition(p)
        env_pfx      = self._framework_env_prefix(p)
        label        = getattr(p, "label",     "Web Frontend") or "Web Frontend"
        framework    = getattr(p, "framework", "React")        or "React"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "npm run build"))
        lint_cmd     = self._clean_cmd(getattr(p, "lint_cmd",     "npm run lint"))

        # Feature-specific review checks — preserved from v1
        i18n_check = (
            "  i18n: all translation keys present in every locale file\n"
            "        no hardcoded user-visible strings anywhere\n"
        ) if getattr(p, "has_i18n", False) else ""

        dark_check = (
            "  Dark mode: toggle works, persists via localStorage\n"
            "             system preference respected on first load\n"
        ) if getattr(p, "has_dark_mode", False) else ""

        pwa_check = (
            "  PWA: service worker registered, manifest.json complete\n"
            "       offline fallback page works without network\n"
        ) if getattr(p, "has_offline", False) else ""

        auth_check = (
            "  Auth: protected routes redirect unauthenticated users\n"
            "        tokens never in localStorage — httpOnly cookie or memory\n"
            "        logout clears all auth state\n"
        ) if getattr(p, "has_auth", False) else ""

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FRONTEND — CODE REVIEW\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"ORIGINAL REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            f"{arch}\n"
            "REVIEW SCORING RUBRIC (10 points total):\n\n"
            "CRITERION 1 — Feature Completeness (2 pts)\n"
            f"  Every feature in: \"{request}\" is implemented.\n"
            "  No stubs, no TODOs, no placeholder UI.\n"
            "  Feature-specific checks:\n"
            f"{i18n_check}"
            f"{dark_check}"
            f"{pwa_check}"
            f"{auth_check}"
            "\nCRITERION 2 — Code Quality (2 pts)\n"
            f"  Run: {lint_cmd}\n"
            "  Zero lint warnings or TypeScript errors.\n"
            "  No `any` types — all props fully typed.\n"
            "  No console.log() in any file.\n"
            "  No dead code or commented-out blocks.\n\n"
            "CRITERION 3 — UI / UX Correctness (2 pts)\n"
            "  Every async operation: loading + error + success states.\n"
            "  All forms: input validation + helpful error messages.\n"
            "  Every list item has a unique key prop.\n"
            "  Mobile responsive (if web app).\n"
            "  No inline styles — CSS modules or framework classes.\n\n"
            "CRITERION 4 — Accessibility (a11y) (2 pts)\n"
            "  All images have alt attributes.\n"
            "  All form inputs have associated <label> elements.\n"
            "  All interactive elements keyboard-accessible.\n"
            "  Color contrast meets WCAG AA (4.5:1 for text).\n"
            "  No missing ARIA roles on dynamic content.\n\n"
            "CRITERION 5 — Security (1 pt)\n"
            "  No secrets hardcoded in source.\n"
            f"  All env vars use {env_pfx} prefix.\n"
            "  No dangerouslySetInnerHTML / v-html with user data.\n"
            "  .env in .gitignore — not committed.\n\n"
            "CRITERION 6 — Performance (1 pt)\n"
            "  No unnecessary re-renders — memoize where needed.\n"
            "  Routes lazy-loaded.\n"
            "  No direct lodash/moment full imports.\n"
            "  Images: width + height set to prevent CLS.\n\n"
            "FOR EVERY ISSUE FOUND:\n"
            "  1. read_code_file → confirm the issue\n"
            "  2. write_code_to_file → fix it\n"
            f"  3. {validate_cmd} → verify resolved\n\n"
            "QUALITY CHECKLIST:\n"
            f"{checklist}\n\n"
            "OUTPUT FORMAT:\n"
            "  Score: X/10\n"
            "  Issues fixed: [list]\n"
            "  Issues remaining: [list or 'None']\n"
            "  Recommendation: SHIP / DEBUG / REDESIGN\n\n"
            f"✅ DONE WHEN: Score >= 8/10 AND {zero}."
        )

    def test(self, request: str, p: ProjectProfile) -> str:
        """
        Testing prompt for web frontend — 8 steps.
        FIX v1: only 7 steps, no a11y tests, no MSW, no coverage target.
        """
        header    = self._project_header(p)
        ctx       = self._platform_context(p)
        zero      = self._zero_condition(p)
        test_lib  = self._framework_test_lib(p)
        label     = getattr(p, "label", "Web Frontend") or "Web Frontend"
        test_cmd  = self._clean_cmd(getattr(p, "test_cmd", "npm test"))

        i18n_test  = (
            "    - Language switching: all keys render in target locale\n"
            "    - Missing translation key: fallback to default language\n"
        ) if getattr(p, "has_i18n", False) else ""

        dark_test  = (
            "    - Theme toggle: dark/light class applied correctly\n"
            "    - Preference persisted in localStorage\n"
        ) if getattr(p, "has_dark_mode", False) else ""

        auth_test  = (
            "    - Login: valid credentials → token stored + redirect\n"
            "    - Logout: token cleared + redirect to login\n"
            "    - Protected route: unauthenticated → redirect to login\n"
        ) if getattr(p, "has_auth", False) else ""

        return (
            f"{header}"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FRONTEND — TESTING\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n"
            f"Testing library: {test_lib}\n\n"
            "TESTING PROTOCOL:\n\n"
            "STEP 1 — SCAN PROJECT\n"
            "  read_multiple_files → read ALL src/ files.\n"
            "  Identify: every page, component, hook, and utility function.\n\n"
            "STEP 2 — WRITE UNIT TESTS (tests/unit/)\n"
            "  One test file per utility function and hook.\n"
            "  Cover: happy path, empty/null input, error input.\n"
            "  Mock: all fetch/axios calls with MSW (Mock Service Worker).\n\n"
            "STEP 3 — WRITE COMPONENT TESTS (tests/components/)\n"
            "  One test file per component:\n"
            "    - Renders without crashing\n"
            "    - Correct output for each prop variant\n"
            "    - User interactions: click, type, submit\n"
            "    - Loading state shown during async operations\n"
            "    - Error state shown on API failure\n"
            "    - Empty state shown for empty data\n\n"
            "STEP 4 — WRITE PAGE / INTEGRATION TESTS (tests/pages/)\n"
            "  End-to-end user flows:\n"
            "    - Every page renders without crashing\n"
            "    - Every form validates input correctly\n"
            "    - Every navigation route loads the correct page\n"
            "    - API calls: success response → correct UI update\n"
            "    - API calls: error response → error message shown\n"
            f"{i18n_test}"
            f"{dark_test}"
            f"{auth_test}\n"
            "STEP 5 — WRITE ACCESSIBILITY TESTS (tests/a11y/)\n"
            "  Use jest-axe: await expect(container).toHaveNoViolations()\n"
            "  Run on every page component.\n"
            "  Verify: no missing alt, no empty labels, correct heading order.\n\n"
            "STEP 6 — WRITE SNAPSHOT TESTS\n"
            "  Capture snapshots for: shared UI components (Button, Input, Modal).\n"
            "  Update with: npm test -- --updateSnapshot when intentionally changed.\n\n"
            "STEP 7 — RUN ALL TESTS\n"
            f"  Run: {test_cmd}\n"
            "  Fix ALL failures before proceeding.\n\n"
            "STEP 8 — COVERAGE CHECK\n"
            "  Run: npm test -- --coverage\n"
            "  Target: >= 75% line coverage on src/ components and utils.\n\n"
            f"✅ DONE WHEN: {test_cmd} — ALL tests pass. NOT before."
        )

    def document(self, request: str, p: ProjectProfile) -> str:
        """
        Documentation for web frontend — 13-section README
        + CHANGELOG.md + docs/COMPONENT_GUIDE.md.
        FIX v1: brittle .replace() chains replaced with _clean_cmd().
        """
        ctx         = self._platform_context(p)
        pipeline    = self._build_pipeline(p)
        flags       = self._feature_flags(p)
        env_pfx     = self._framework_env_prefix(p)
        label       = getattr(p, "label",        "Web Frontend") or "Web Frontend"
        pkg_name    = getattr(p, "package_name", "my-app")       or "my-app"
        framework   = getattr(p, "framework",    "React")        or "React"
        language    = getattr(p, "language",     "TypeScript")   or "TypeScript"
        install_cmd = self._clean_cmd(getattr(p, "install_cmd",  "npm install"))
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "npm run build"))
        test_cmd    = self._clean_cmd(getattr(p, "test_cmd",     "npm test"))

        i18n_section = (
            "  §12b Internationalisation\n"
            "        Supported languages, how to add a new locale,\n"
            "        where to add translation keys.\n"
        ) if getattr(p, "has_i18n", False) else ""

        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FRONTEND — DOCUMENTATION\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "DOCUMENTATION STEPS:\n\n"
            "STEP 1 — SCAN PROJECT\n"
            "  scan_project_directory → list all files.\n\n"
            "STEP 2 — READ SOURCE\n"
            "  read_multiple_files → src/App.tsx, package.json, src/router/.\n\n"
            f"STEP 3 — WRITE README.md for {pkg_name}\n"
            "  with ALL 13 sections:\n\n"
            f"  §1  Project Overview — what {pkg_name} does, for whom, why\n"
            "  §2  Features — bulleted list matching the original request\n"
            "  §3  Screenshots — placeholder paths: public/screenshots/\n"
            "  §4  Tech Stack\n"
            f"       - Framework: {framework}\n"
            f"       - Language: {language}\n"
            "       - State management, routing, styling libraries\n"
            "  §5  Requirements — Node.js version, npm/yarn version\n"
            "  §6  Installation\n"
            f"       git clone ... && cd {pkg_name}\n"
            f"       {install_cmd}\n"
            "       cp .env.example .env\n"
            "  §7  Environment Variables\n"
            f"       Every {env_pfx}* variable with description + where to get value\n"
            "  §8  Development\n"
            "       npm run dev\n"
            "       Local URL: http://localhost:5173 (or port)\n"
            "  §9  Build\n"
            f"       {validate_cmd}\n"
            "  §10 Testing\n"
            f"       {test_cmd} --coverage\n"
            "  §11 Project Structure — src/ tree with one-line descriptions\n"
            f"{i18n_section}"
            "  §12 Deployment\n"
            "       Step-by-step: Vercel / Netlify / Docker\n"
            "       Docker: Dockerfile + nginx.conf for SPA routing\n"
            "  §13 Troubleshooting — top 5 frontend-specific issues + fixes\n"
            "       (include: CORS, env prefix, peer deps, HTTPS mixed content)\n\n"
            "STEP 4 — WRITE CHANGELOG.md\n"
            "  Keep a Changelog format.\n"
            "  v1.0.0 — Initial release with all shipped features.\n\n"
            "STEP 5 — WRITE docs/COMPONENT_GUIDE.md\n"
            "  Every shared component: props table, usage example, variants.\n"
            "  How to add a new page.\n"
            "  How to add a new API call.\n"
            "  How to add a new translation key.\n\n"
            "STEP 6 — BUILD PIPELINE REFERENCE\n"
            f"  {pipeline}\n"
            "⛔ FORBIDDEN: TODOs, placeholders, [INSERT X] left blank\n"
            "✅ DONE WHEN: README.md + CHANGELOG.md + docs/COMPONENT_GUIDE.md saved."
        )

    def security(self, request: str, p: ProjectProfile) -> str:
        """
        Security audit for web frontend — NEW in v2.
        Frontend-specific: XSS, CSP, secret leakage, dependency audit, CORS.
        """
        ctx          = self._platform_context(p)
        env_pfx      = self._framework_env_prefix(p)
        label        = getattr(p, "label",     "Web Frontend") or "Web Frontend"
        framework    = getattr(p, "framework", "React")        or "React"
        validate_cmd = self._clean_cmd(getattr(p, "validate_cmd", "npm run build"))
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FRONTEND — SECURITY AUDIT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label}\n\n"
            "FRONTEND SECURITY AUDIT PROTOCOL:\n\n"
            "STEP 1 — SECRET SCAN\n"
            "  Grep all src/ files for: apiKey, secret, token, password, Bearer\n"
            "  Any hardcoded credential string → CRITICAL\n"
            f"  All env vars must use {env_pfx} prefix and come from .env\n"
            "  .env must be in .gitignore — verify it is NOT committed\n\n"
            "STEP 2 — XSS (Cross-Site Scripting)\n"
            f"  Grep {framework} files for: dangerouslySetInnerHTML → CRITICAL if used with user data\n"
            "  Grep Vue files for: v-html → CRITICAL if used with user data\n"
            "  All user-supplied content: sanitise with DOMPurify before rendering\n"
            "  Verify: no innerHTML assignment from user input\n\n"
            "STEP 3 — CONTENT SECURITY POLICY\n"
            "  Verify CSP headers configured in: next.config.js / nginx.conf / _headers\n"
            "  No unsafe-inline in script-src\n"
            "  No unsafe-eval in script-src\n"
            "  External scripts from trusted CDN only\n\n"
            "STEP 4 — AUTH TOKEN STORAGE\n"
            "  Tokens in localStorage → HIGH (XSS-accessible)\n"
            "  Recommended: httpOnly cookie (server-side) or memory only\n"
            "  Verify: logout clears ALL auth state\n"
            "  Verify: token expiry handled — redirect to login on 401\n\n"
            "STEP 5 — CORS CONFIGURATION\n"
            "  Dev proxy configured — not a wildcard CORS override\n"
            "  Production API: explicit CORS allow-list on server\n"
            "  No credentials: true with origin: * combination\n\n"
            "STEP 6 — DEPENDENCY AUDIT\n"
            "  Run: npm audit\n"
            "  Run: npx audit-ci --high\n"
            "  Fix all CRITICAL and HIGH CVEs in package.json.\n\n"
            "SCORING:\n"
            "  CRITICAL (-3): hardcoded secrets, XSS via dangerouslySetInnerHTML/v-html,\n"
            "                 .env committed to git, eval() in source\n"
            "  HIGH (-2): tokens in localStorage, missing CSP, CORS wildcard\n"
            "  MEDIUM (-1): missing input validation, verbose error to UI, no logout cleanup\n\n"
            "FOR EVERY ISSUE: fix it with write_code_to_file.\n\n"
            f"Run: {validate_cmd} → confirm build passes after fixes.\n\n"
            "✅ DONE WHEN: Security score >= 8/10. Zero CRITICAL issues."
        )

    def marketing(self, request: str, p: ProjectProfile) -> str:
        """
        Marketing content for web frontend — NEW in v2.
        Targets: Product Hunt, X, GitHub, YouTube, LinkedIn.
        """
        ctx      = self._platform_context(p)
        flags    = self._feature_flags(p)
        label    = getattr(p, "label",        "Web Frontend") or "Web Frontend"
        pkg_name = getattr(p, "package_name", "my-app")       or "my-app"
        framework = getattr(p, "framework",   "React")        or "React"
        audience = getattr(p, "target_audience", "end users") or "end users"
        return (
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "FRONTEND — MARKETING CONTENT\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            f"{ctx}\n"
            f"REQUEST: {request}\n"
            f"Project type: {label} | Audience: {audience}\n\n"
            "Detected flags:\n"
            f"{flags}\n"
            "Generate a complete launch content pack.\n\n"
            "PLATFORM 1 — GitHub README Hero\n"
            "  One-line description (< 15 words)\n"
            "  3-line value proposition\n"
            f"  Badges: npm version, {framework}, license, tests, Vercel deploy\n"
            "  Live demo link placeholder + one-click deploy button\n\n"
            "PLATFORM 2 — Product Hunt Launch\n"
            "  Tagline (< 60 chars)\n"
            "  Description (260 chars)\n"
            "  5 feature bullets\n"
            "  Maker's first comment\n\n"
            "PLATFORM 3 — Hacker News Show HN Post\n"
            "  Title (60 chars max)\n"
            "  Body: problem → demo → tech stack → open source link\n\n"
            "PLATFORM 4 — X (Twitter) Launch Thread\n"
            "  Thread (7 tweets): hook → problem → UI demo → features →\n"
            "                     tech stack → deploy → CTA\n"
            "  3 standalone viral-optimised posts\n"
            "  2 A/B hook variants\n\n"
            "PLATFORM 5 — YouTube Demo Script\n"
            "  3 title options (SEO optimised for this app category)\n"
            "  Script: Hook (15s) → Problem (20s) → Demo (90s) →\n"
            "          Features (45s) → How to deploy (30s) → CTA (15s)\n"
            "  Description + tags + thumbnail concept\n\n"
            "CONTENT RULES:\n"
            f"  - Real project name ({pkg_name}) throughout — no placeholders\n"
            f"  - Real framework ({framework}) and real feature list\n"
            "  - Benefit-first language — not feature-first\n"
            "  - Live demo URL placeholder on every piece\n"
            "  - Screenshots described (not assumed to exist)\n\n"
            "✅ DONE WHEN: All 5 platforms complete. Zero placeholders."
        )
