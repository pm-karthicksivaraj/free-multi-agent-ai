# ============================================================
# templates/rust.py — Rust / CLI / Systems Templates
# Stub: inherits all base methods — override as needed
# ============================================================
from templates.base import BaseTemplates
from core.project_detector import ProjectProfile


class RustTemplates(BaseTemplates):

    def code(self, request: str, p: ProjectProfile,
             mode: str = "new") -> str:
        header    = self._project_header(p)
        checklist = self._checklist_str(p)
        required  = self._required_files_str(p)
        return (
            f"{header}"
            f"Write 100% complete Rust code for: {request}\n\n"
            f"MANDATORY SEQUENCE:\n\n"
            f"STEP 1: write_code_to_file → Cargo.toml\n"
            f"  [package] name, version, edition = '2021'\n"
            f"  [dependencies] with exact crates.io versions\n\n"
            f"STEP 2: {p.install_cmd}\n"
            f"  READ output — fix dependency conflicts.\n\n"
            f"STEP 3: Write ALL source files:\n"
            f"        {required}\n"
            f"  Rules:\n"
            f"  • No unwrap() in production code — use ? operator\n"
            f"  • Explicit lifetimes where compiler requires\n"
            f"  • Use thiserror for custom error types\n"
            f"  • Prefer iterators over manual index loops\n\n"
            f"STEP 4: {p.validate_cmd}\n"
            f"  Read EVERY compiler error and warning.\n"
            f"  Common Rust errors:\n"
            f"  • E0308 — type mismatch → check return type\n"
            f"  • E0382 — use after move → clone or borrow\n"
            f"  • E0499 — double borrow → restructure ownership\n"
            f"  • E0277 — trait not implemented → add derive or impl\n\n"
            f"STEP 5: Fix ALL errors. cargo clippy — fix warnings.\n\n"
            f"STEP 6: Security check:\n"
            f"  • No unsafe blocks without explicit justification\n"
            f"  • No secrets in source — use env vars\n"
            f"  • Validate all external input\n\n"
            f"STEP 7: Confirm {p.zero_condition}\n\n"
            f"CHECKLIST:\n{checklist}\n\n"
            f"⛔ FORBIDDEN: unwrap(), todo!(), stubs, unsafe without reason\n"
            f"✅ DONE WHEN: {p.zero_condition} confirmed."
        )

    def debug(self, request: str, p: ProjectProfile) -> str:
        header = self._project_header(p)
        return (
            f"{header}"
            f"DEBUG Rust project: {request}\n\n"
            f"STEP 1: scan_project_directory\n"
            f"STEP 2: {p.validate_cmd} — read full compiler output\n"
            f"STEP 3: For EACH error:\n"
            f"  a. read_code_file → find root cause\n"
            f"  b. write_code_to_file → fix ownership / types\n"
            f"  c. {p.validate_cmd} → verify fixed\n\n"
            f"STEP 4: Run cargo clippy — fix all warnings\n\n"
            f"✅ DONE WHEN: {p.zero_condition} confirmed."
        )
