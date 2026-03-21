# ============================================================
# templates/swift.py — Swift / iOS / macOS / SwiftUI Templates
# Covers: SwiftUI apps, UIKit, Swift CLI tools
# ============================================================
from templates.base import BaseTemplates
from core.project_detector import ProjectProfile


class SwiftTemplates(BaseTemplates):

    def research(self, request: str, p: ProjectProfile) -> str:
        deps = self._deps_str(p)
        framework = p.framework or "SwiftUI"
        return (
            f"Research the best Swift implementation for: {request}\n\n"
            f"Framework: {framework} | Database: {p.database or 'none'}\n\n"
            f"Output ALL of the following (max 400 words):\n"
            f"1. Exact Swift Package Manager versions for: {deps}\n"
            f"   Format: .package(url: '...', from: 'x.y.z')\n"
            f"2. Recommended architecture (MVVM/TCA/MV) + reason\n"
            f"3. Complete project folder structure\n"
            f"4. Required Xcode settings and capabilities\n"
            f"   (Info.plist keys, entitlements, signing)\n"
            f"5. Common SwiftUI/UIKit pitfalls for this feature set\n"
            f"6. Security recommendations (Keychain, ATS, encryption)\n\n"
            f"DONE WHEN: All 6 sections with REAL SPM versions."
        )

    def plan(self, request: str, p: ProjectProfile) -> str:
        header    = self._project_header(p)
        required  = self._required_files_str(p)
        checklist = self._checklist_str(p)
        framework = p.framework or "SwiftUI"
        return (
            f"{header}"
            f"REQUEST: {request}\n\n"
            f"SECTION 1 — Package.swift\n"
            f"Complete Package.swift with exact SPM dependencies.\n\n"
            f"SECTION 2 — FILE TREE\n"
            f"Every file to create:\n        {required}\n"
            f"Standard {framework} layout:\n"
            f"  Sources/App/App.swift          — entry point\n"
            f"  Sources/Views/                 — SwiftUI views\n"
            f"  Sources/ViewModels/            — observable objects\n"
            f"  Sources/Models/                — data structures\n"
            f"  Sources/Services/              — API/DB layer\n"
            f"  Sources/Utilities/             — helpers/extensions\n"
            f"  Resources/Assets.xcassets      — images/colors\n\n"
            f"SECTION 3 — TYPE SIGNATURES\n"
            f"Per file: struct/class names, @Published vars, methods\n\n"
            f"SECTION 4 — BUILD ORDER\n"
            f"1. Package.swift\n"
            f"2. Models (Codable structs)\n"
            f"3. Services (networking/storage)\n"
            f"4. ViewModels (@ObservableObject)\n"
            f"5. Reusable Views (components)\n"
            f"6. Screen Views (pages)\n"
            f"7. App.swift entry point\n"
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
        framework = p.framework or "SwiftUI"
        return (
            f"{header}"
            f"Write 100% complete Swift code for: {request}\n\n"
            f"Framework: {framework} | Database: {p.database or 'none'}\n\n"
            f"MANDATORY SEQUENCE — do NOT skip or reorder:\n\n"
            f"STEP 1: Read plan from previous task output.\n\n"
            f"STEP 2: write_code_to_file → Package.swift\n"
            f"  Complete SPM manifest with all dependencies.\n\n"
            f"STEP 3: {p.install_cmd}\n"
            f"  READ output — resolve any package conflicts.\n\n"
            f"STEP 4: Write ALL source files in build order:\n"
            f"        {required}\n"
            f"  Rules per file:\n"
            f"  • Use Swift concurrency (async/await) not callbacks\n"
            f"  • @MainActor on all UI-touching code\n"
            f"  • Value types (struct) for models, classes for services\n"
            f"  • Protocol-oriented design for testability\n"
            f"  • No force unwrap (!) in production — use guard/if let\n"
            f"  • SwiftUI views: body must be pure, no side effects\n\n"
            f"STEP 5: {p.validate_cmd}\n"
            f"  Read every error. Common Swift errors:\n"
            f"  • 'Cannot find type X' → missing import or wrong module\n"
            f"  • '@MainActor' error   → mark function @MainActor\n"
            f"  • Sendable warning     → mark type Sendable or use @unchecked\n"
            f"  • Optional unwrap crash → replace ! with guard let\n"
            f"  • 'Escaping closure captures mutating self' → use class\n\n"
            f"STEP 6: Fix ALL errors.\n\n"
            f"STEP 7: Light security check:\n"
            f"  • Sensitive data in Keychain, not UserDefaults\n"
            f"  • No hardcoded API keys — use xcconfig or environment\n"
            f"  • ATS (App Transport Security) not disabled in plist\n"
            f"  • Biometric auth used where appropriate\n\n"
            f"STEP 8: Confirm {p.zero_condition}\n\n"
            f"CHECKLIST:\n{checklist}\n\n"
            f"⛔ FORBIDDEN: force unwrap (!), callbacks, stubs, TODOs\n"
            f"✅ DONE WHEN: {p.zero_condition} confirmed."
        )

    def debug(self, request: str, p: ProjectProfile) -> str:
        header = self._project_header(p)
        return (
            f"{header}"
            f"DEBUG Swift project: {request}\n\n"
            f"STEP 1: scan_project_directory → map all files\n\n"
            f"STEP 2: {p.validate_cmd}\n"
            f"  Capture full compiler output. Read every line.\n\n"
            f"STEP 3: For EACH error:\n"
            f"  a. read_code_file → find root cause\n"
            f"  b. write_code_to_file → surgical fix\n"
            f"  c. {p.validate_cmd} → verify fixed\n\n"
            f"STEP 4: Common Swift root causes:\n"
            f"  • Missing @Published → add to ViewModel property\n"
            f"  • View not updating  → check @StateObject vs @ObservedObject\n"
            f"  • Threading crash    → move UI update to @MainActor\n"
            f"  • Memory leak        → check [weak self] in closures\n"
            f"  • Preview crash      → mock dependencies in PreviewProvider\n\n"
            f"STEP 5: Confirm {p.zero_condition}\n\n"
            f"✅ DONE WHEN: {p.zero_condition} confirmed."
        )

    def review(self, request: str, p: ProjectProfile) -> str:
        return (
            f"ORIGINAL REQUEST: {request}\n\n"
            f"SWIFT CODE REVIEW:\n\n"
            f"CATEGORY 1 — Feature Completeness (3pts)\n"
            f"  Every feature: ✅ present | ❌ missing\n"
            f"  Missing → add with write_code_to_file\n\n"
            f"CATEGORY 2 — Code Quality (3pts)\n"
            f"  Run: {p.lint_cmd}\n"
            f"  Check: no force unwrap, SwiftLint rules,\n"
            f"  proper async/await, no retain cycles\n\n"
            f"CATEGORY 3 — Security (2pts)\n"
            f"  • Sensitive data in Keychain not UserDefaults\n"
            f"  • No hardcoded secrets\n"
            f"  • ATS not disabled\n"
            f"  • Input validated before use\n\n"
            f"CATEGORY 4 — Performance (2pts)\n"
            f"  • No heavy work on main thread\n"
            f"  • Images lazy loaded\n"
            f"  • Lists use LazyVStack/LazyHStack for large data\n\n"
            f"Fix every issue with write_code_to_file.\n"
            f"Output: Score X/10 | Fixed | Remaining\n\n"
            f"✅ DONE WHEN: Score ≥ 8/10."
        )

    def test(self, request: str, p: ProjectProfile) -> str:
        header = self._project_header(p)
        return (
            f"{header}"
            f"REQUEST: {request}\n\n"
            f"SWIFT TEST SUITE:\n\n"
            f"STEP 1: scan_project_directory\n\n"
            f"STEP 2: Write test files:\n"
            f"  • Tests/UnitTests/      — ViewModel + Service tests\n"
            f"  • Tests/UITests/        — SwiftUI interaction tests\n"
            f"  • Tests/IntegrationTests/— end-to-end flow tests\n"
            f"  Rules:\n"
            f"  • XCTest for unit + UI testing\n"
            f"  • Mock protocols with custom test doubles\n"
            f"  • Async tests: use async/await with XCTestExpectation\n"
            f"  • UI tests: use XCUIApplication for interactions\n\n"
            f"STEP 3: {p.test_cmd} → fix all failures\n\n"
            f"✅ DONE WHEN: {p.test_cmd} → all pass."
        )
