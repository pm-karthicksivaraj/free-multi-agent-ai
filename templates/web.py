# ============================================================
# templates/web.py — Frontend / Fullstack Templates
# Covers: React, Vue, Next.js, plain JS/TS
# ============================================================
from templates.base import BaseTemplates
from core.project_detector import ProjectProfile


class WebTemplates(BaseTemplates):

    def research(self, request: str, p: ProjectProfile) -> str:
        deps = self._deps_str(p)
        return (
            f"Research the best web implementation for: {request}\n\n"
            f"Framework: {p.framework} | Language: {p.language}\n\n"
            f"Output ALL of the following (max 400 words):\n"
            f"1. Exact npm package versions for: {deps}\n"
            f"   Format: 'package': '^x.y.z'\n"
            f"2. Recommended architecture (CSR/SSR/SSG/Islands) + reason\n"
            f"3. Complete src/ folder structure\n"
            f"4. TypeScript config if applicable\n"
            f"5. Common pitfalls for this specific stack\n"
            f"6. Security recommendations (CSP, XSS, CORS)\n\n"
            f"DONE WHEN: All 6 sections with REAL npm versions."
        )

    def plan(self, request: str, p: ProjectProfile) -> str:
        header    = self._project_header(p)
        required  = self._required_files_str(p)
        checklist = self._checklist_str(p)
        return (
            f"{header}"
            f"REQUEST: {request}\n\n"
            f"SECTION 1 — package.json\n"
            f"Complete package.json with exact npm versions.\n\n"
            f"SECTION 2 — FILE TREE\n"
            f"Every file to create:\n        {required}\n"
            f"Format: path/to/file.tsx — purpose\n\n"
            f"SECTION 3 — COMPONENT SIGNATURES\n"
            f"Per component: props interface, state, emitted events\n\n"
            f"SECTION 4 — BUILD ORDER\n"
            f"1. package.json + tsconfig\n"
            f"2. Types / interfaces\n"
            f"3. API layer / hooks\n"
            f"4. Store / state management\n"
            f"5. Shared components\n"
            f"6. Page components\n"
            f"7. App entry point\n"
            f"8. Tests\n\n"
            f"SECTION 5 — QUALITY CHECKLIST\n"
            f"{checklist}\n\n"
            f"DONE WHEN: All 5 sections. No ambiguity."
        )

    def code(self, request: str, p: ProjectProfile,
             mode: str = "new") -> str:
        header    = self._project_header(p)
        checklist = self._checklist_str(p)
        required  = self._required_files_str(p)
        return (
            f"{header}"
            f"Write 100% complete web code for: {request}\n\n"
            f"Framework: {p.framework} | Language: {p.language}\n\n"
            f"MANDATORY SEQUENCE — do NOT skip or reorder:\n\n"
            f"STEP 1: Read plan from previous task output.\n\n"
            f"STEP 2: write_code_to_file → package.json\n"
            f"  Exact versions, scripts: dev/build/test/lint\n\n"
            f"STEP 3: write_code_to_file → tsconfig.json (if TS)\n"
            f"  strict: true, no implicit any\n\n"
            f"STEP 4: {p.install_cmd}\n"
            f"  READ output — fix peer dependency conflicts.\n\n"
            f"STEP 5: Write ALL source files in build order:\n"
            f"        {required}\n"
            f"  Rules per file:\n"
            f"  • Strict TypeScript — no 'any' types\n"
            f"  • Components modular — single responsibility\n"
            f"  • Props fully typed with interfaces\n"
            f"  • No inline styles — use CSS modules or Tailwind\n\n"
            f"STEP 6: {p.validate_cmd}\n"
            f"  Read every error.\n"
            f"  Common web errors:\n"
            f"  • TS2345 — wrong prop type → fix interface\n"
            f"  • Cannot find module → check import path\n"
            f"  • React Hook violation → hooks only in components\n"
            f"  • Hydration mismatch (Next.js) → use dynamic import\n\n"
            f"STEP 7: Fix ALL errors.\n\n"
            f"STEP 8: Light security check:\n"
            f"  • No API keys in frontend source code\n"
            f"  • All API keys in .env.local (NEXT_PUBLIC_ only for public)\n"
            f"  • Sanitize user input before rendering (no dangerouslySetInnerHTML)\n"
            f"  • CORS configured correctly on any backend calls\n\n"
            f"STEP 9: Confirm {p.zero_condition}\n\n"
            f"CHECKLIST:\n{checklist}\n\n"
            f"⛔ FORBIDDEN: any type, stubs, TODOs, hardcoded secrets\n"
            f"✅ DONE WHEN: {p.zero_condition} confirmed."
        )

    def debug(self, request: str, p: ProjectProfile) -> str:
        header = self._project_header(p)
        return (
            f"{header}"
            f"DEBUG web project: {request}\n\n"
            f"STEP 1: scan_project_directory → map all files\n\n"
            f"STEP 2: {p.validate_cmd}\n"
            f"  Capture FULL error output. Read every line.\n\n"
            f"STEP 3: For EACH error:\n"
            f"  a. read_code_file → find root cause\n"
            f"  b. write_code_to_file → surgical fix\n"
            f"  c. {p.validate_cmd} → verify fixed\n\n"
            f"STEP 4: Common web root causes:\n"
            f"  • Missing import    → add correct import statement\n"
            f"  • Type mismatch     → fix interface or cast correctly\n"
            f"  • undefined is not a function → null check before call\n"
            f"  • Module not found  → check path, check tsconfig paths\n"
            f"  • CORS error        → fix backend headers or proxy config\n\n"
            f"STEP 5: Confirm {p.zero_condition}\n\n"
            f"✅ DONE WHEN: {p.zero_condition} confirmed."
        )

    def review(self, request: str, p: ProjectProfile) -> str:
        return (
            f"ORIGINAL REQUEST: {request}\n\n"
            f"WEB CODE REVIEW:\n\n"
            f"CATEGORY 1 — Feature Completeness (3pts)\n"
            f"  Every requested feature: ✅ present | ❌ missing\n"
            f"  Missing → add with write_code_to_file\n\n"
            f"CATEGORY 2 — Code Quality (3pts)\n"
            f"  Run: {p.lint_cmd}\n"
            f"  Check: no any types, component size < 200 lines,\n"
            f"  props typed, hooks follow rules-of-hooks\n\n"
            f"CATEGORY 3 — Security (2pts)\n"
            f"  • No secrets in frontend source\n"
            f"  • No dangerouslySetInnerHTML\n"
            f"  • Content Security Policy headers set\n"
            f"  • Dependencies not CVE-listed\n\n"
            f"CATEGORY 4 — Performance (2pts)\n"
            f"  • Code splitting / lazy loading in place\n"
            f"  • Images optimized\n"
            f"  • No unnecessary re-renders\n\n"
            f"Fix every issue with write_code_to_file.\n"
            f"Output: Score X/10 | Fixed | Remaining\n\n"
            f"✅ DONE WHEN: Score ≥ 8/10."
        )

    def test(self, request: str, p: ProjectProfile) -> str:
        header = self._project_header(p)
        return (
            f"{header}"
            f"REQUEST: {request}\n\n"
            f"WEB TEST SUITE:\n\n"
            f"STEP 1: scan_project_directory\n\n"
            f"STEP 2: Write test files:\n"
            f"  • __tests__/unit/       — hooks, utils, helpers\n"
            f"  • __tests__/components/ — render, interactions\n"
            f"  • __tests__/integration/— full page flows\n"
            f"  Rules:\n"
            f"  • Use React Testing Library (not enzyme)\n"
            f"  • Test user behavior, not implementation\n"
            f"  • Mock all network calls with MSW or jest.mock\n\n"
            f"STEP 3: {p.test_cmd} → fix all failures\n\n"
            f"STEP 4: Re-run until ALL pass.\n\n"
            f"✅ DONE WHEN: {p.test_cmd} → all pass."
        )
