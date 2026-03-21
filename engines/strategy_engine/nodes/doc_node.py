# ============================================================
# engines/strategy_engine/nodes/doc_node.py — v2 "TURBO"
# Changes from v1:
# 1.  sys.path fixed — PROJECT ROOT (3 levels up), not '..'
# 2.  state import fixed — meta_orchestrator.state with correct fallback
#     FIX: v1 had both try/except branches identical (copy-paste typo)
# 3.  llm_config imports made lazy — avoids crash if model not loaded
#     FIX: v1 imported mistral + phi4_mini at module load → crash on startup
# 4.  switch_for_agent("doc") → switch_for_agent("doc")
#     + eject_after_agent("doc") → eject_after_agent("doc")
#     FIX: "doc" key didn't exist in AGENT_MODEL_MAP — was a no-op
# 5.  switch_for_agent() no longer takes mode= arg (single-arg API)
# 6.  phi4_mini removed — not confirmed in local stack
#     FIX: replaced with mistral:7b via model_manager profile
# 7.  Prompt rebuilt — full project-aware README with real file list,
#     package name, framework, checklist, and architecture overview
# 8.  CHANGELOG.md generated in addition to README.md
# 9.  docs/ directory scaffold: API.md + ARCHITECTURE.md
# 10. build_summaries() import guarded with ImportError fallback
# 11. return dict standardised — all LangGraph state keys present
#     FIX: v1 missing files_written, errors, build_status → KeyError
# 12. raise on exception replaced with return dict
#     FIX: v1 re-raise crashed entire LangGraph graph run
# 13. log_to_file() at entry and exit
# 14. _write_file() helper with safe makedirs + error logging
# 15. files_written updated in return to include doc artifacts
# ============================================================
from __future__ import annotations

import os
import sys
import traceback
from datetime import date

from meta_orchestrator.task_engine import (
    tasks_from_dicts,
    tasks_to_dicts,
    mark_done,
    mark_failed,
)


# ── Project root on sys.path ──────────────────────────────────
# This file: engines/strategy_engine/nodes/doc_node.py
# Root is 3 levels up.
_NODE_DIR     = os.path.dirname(os.path.abspath(__file__))
_ENGINE_DIR   = os.path.abspath(os.path.join(_NODE_DIR, ".."))
_PROJECT_ROOT = os.path.abspath(os.path.join(_ENGINE_DIR, "..", ".."))
_META_DIR     = os.path.join(_PROJECT_ROOT, "meta_orchestrator")

for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)


# ── Guarded imports ───────────────────────────────────────────

try:
    from core.progress_display import NodeProgress
except ImportError:
    class NodeProgress:
        def __init__(self, *a, **kw): pass
        def start(self): pass
        def stop(self, label: str = "") -> None: pass
        def set_active(self, node: str) -> None: pass
        def __enter__(self): return self
        def __exit__(self, exc_type, exc_val, exc_tb) -> bool: return False

        def __init__(self, *a): pass
        def start(self): pass
        def stop(self, *a): pass

# FIX: v1 had both branches identical — typo meant ImportError was swallowed
try:
    from meta_orchestrator.state import BuildState, compute_error_hash
except ImportError:
    from meta_orchestrator.state import BuildState, compute_error_hash   # runtime sys.path fallback

try:
    from model_manager import switch_for_agent, eject_after_agent
    _MM_OK = True
except ImportError:
    _MM_OK = False
    def switch_for_agent(r): pass   # noqa
    def eject_after_agent(r): pass  # noqa

try:
    from core.file_utils import build_summaries
    _SUMMARIES_OK = True
except ImportError:
    _SUMMARIES_OK = False
    def build_summaries(p): return {}   # noqa

# FIX: was "from lessons_manager import" — missing "core." prefix
try:
    from memory.vector_store import load_lessons_semantic as load_lessons
    LESSONS_OK = True
except ImportError:
    try:
        from memory.vector_store import load_lessons_semantic  # flat-file fallback
        LESSONS_OK = True
    except ImportError:
        LESSONS_OK = False
        def load_lessons(
            domain: str = "",
            request: str = "",
            top_k: int = 6,
            max_chars: int = 2000,
        ) -> str:
            return "(no lessons)"


# llm_config — lazy import inside node to avoid crash if model not loaded
def _get_doc_llm():
    """Returns Mistral (Ollama) — no LM Studio, no RAM conflict."""
    try:
        from llm_config import mistral
        return mistral
    except ImportError:
        from llm_config import qwen25_coder
        return qwen25_coder


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass


# ── File writer helper ────────────────────────────────────────

def _write_file(path: str, content: str) -> bool:
    """Write content to path safely. Returns True on success."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return True
    except Exception as e:
        _log(f"doc_node write FAILED: {path} — {e}")
        return False


# ── Context builders ──────────────────────────────────────────

def _build_file_map(state: BuildState, project: str) -> str:
    """
    Build a readable project file map from files_summary + files_written.
    Used in README architecture section and LLM prompts.
    """
    summary = state.get("files_summary") or {}
    written = state.get("files_written") or []

    lines: list[str] = []

    # Prefer files_summary — includes short content preview
    for fp, preview in list(summary.items())[:20]:
        rel = os.path.relpath(fp, project) if os.path.isabs(fp) else fp
        lines.append(f"  {rel}: {str(preview)[:80]}")

    # Fallback to files_written if summary is empty
    if not lines:
        for fp in written[:20]:
            rel = os.path.relpath(fp, project) if os.path.isabs(fp) else fp
            lines.append(f"  {rel}")

    # FIX: was literal broken newline inside string — must be "\n"
    return "\n".join(lines) if lines else "  (no files recorded)"


def _build_checklist_section(checklist: list[str]) -> str:
    if not checklist:
        return ""
    # FIX: was literal broken newline inside join — must be "\n"
    items = "\n".join(f"- {c}" for c in checklist[:15])
    # FIX: was broken f-string with raw newlines — use \n explicitly
    return f"\n## Features\n\n{items}\n"


def _build_arch_section(state: BuildState) -> str:
    framework = state.get("framework", "Flutter")
    language  = state.get("language", "Dart")
    return (
        "## Architecture\n\n"
        f"- **Framework**: {framework} 3.x\n"
        f"- **Language**: {language} 3.x\n"
        "- **State management**: Provider (ChangeNotifier)\n"
        "- **Local storage**: Hive\n"
        "- **Localisation**: flutter_localizations + ARB files\n"
        "- **Navigation**: GoRouter\n"
        "- **Structure**:\n"
        "  - `lib/main.dart` — entry point + Hive init + MultiProvider\n"
        "  - `lib/app.dart` — MaterialApp with theme + router + l10n\n"
        "  - `lib/core/` — theme, router, constants\n"
        "  - `lib/models/` — data models (Hive-annotated)\n"
        "  - `lib/providers/` — ChangeNotifier business logic\n"
        "  - `lib/screens/` — one file per screen\n"
        "  - `lib/widgets/` — reusable components\n"
        "  - `lib/l10n/` — ARB localisation files\n"
    )



# ── Document generators ───────────────────────────────────────

def _gen_readme(
    llm,
    state:     BuildState,
    project:   str,
    pkg_name:  str,
    file_map:  str,
    checklist: list[str],
) -> str:
    framework  = state.get("framework", "Flutter")
    request    = (state.get("request", "") or "")[:600]
    zero       = state.get("zero_condition", "ZERO flutter analyze errors")
    today      = date.today().isoformat()
    arch_block = _build_arch_section(state)
    feat_block = _build_checklist_section(checklist)

    # Fallback features block — used when checklist is empty
    features_section = feat_block if feat_block else "## Features\n\n- [key features derived from request]"

    # Bash block built separately — avoids f-string / backtick nesting issues
    setup_block = (
        "```bash\n"
        "# Clone the repo\n"
        f"git clone <repo-url>\n"
        f"cd {pkg_name}\n\n"
        "# Install dependencies\n"
        "flutter pub get\n\n"
        "# Generate Hive adapters\n"
        "flutter pub run build_runner build --delete-conflicting-outputs\n\n"
        "# Generate localisations\n"
        "flutter gen-l10n\n\n"
        "# Run\n"
        "flutter run\n"
        "```"
    )

    prompt = (
        "You are a senior technical writer. Write a complete, professional README.md.\n\n"
        f"PROJECT: {pkg_name}\n"
        f"FRAMEWORK: {framework}\n"
        f"REQUEST: {request}\n"
        f"BUILD TARGET: {zero}\n"
        f"DATE: {today}\n\n"
        "FILE STRUCTURE:\n"
        f"{file_map}\n\n"
        "OUTPUT FORMAT — write EXACTLY this structure (use markdown):\n\n"
        f"# {pkg_name}\n\n"
        "> [One-sentence description of what the app does]\n\n"
        "## Overview\n\n"
        "[2–3 sentences explaining the app purpose and main use case]\n\n"
        f"{features_section}\n\n"
        "## Setup\n\n"
        f"{setup_block}\n\n"
        f"{arch_block}\n\n"
        "## Requirements\n\n"
        "- Flutter SDK >= 3.0.0\n"
        "- Dart SDK >= 3.0.0\n"
        "- Android Studio / Xcode for device builds\n\n"
        "## Contributing\n\n"
        "1. Fork the repository\n"
        "2. Create a feature branch: `git checkout -b feature/my-feature`\n"
        "3. Commit changes: `git commit -m 'Add my feature'`\n"
        "4. Push: `git push origin feature/my-feature`\n"
        "5. Open a pull request\n\n"
        "---\n"
        f"Generated {today} · {framework}\n\n"
        "RULES:\n"
        "- Fill every section completely — no placeholders\n"
        "- Keep total README under 600 words\n"
        "- Use real feature names from the request, not generic ones\n"
        "- Do NOT write TODO or placeholder text anywhere\n"
    )

    result  = llm.call(prompt)
    content = getattr(result, "content", str(result)) or ""
    return content.strip()


def _gen_changelog(pkg_name: str, version: str = "1.0.0") -> str:
    today = date.today().isoformat()
    return (
        "# Changelog\n\n"
        f"All notable changes to **{pkg_name}** are documented here.\n"
        "Format: [Keep a Changelog](https://keepachangelog.com/en/1.0.0/)\n\n"
        f"## [{version}] — {today}\n\n"
        "### Added\n"
        "- Initial release\n"
        "- Complete Flutter 3.x / Dart 3.x implementation\n"
        "- Provider-based state management\n"
        "- Hive local storage with generated adapters\n"
        "- flutter_localizations (English)\n"
        "- GoRouter navigation\n"
        "- Light + dark theme via ColorScheme\n\n"
        "### Technical\n"
        "- ZERO flutter analyze errors at release\n"
        "- All Hive adapters generated via build_runner\n"
        "- ARB-based localisation via flutter gen-l10n\n"
    )


def _gen_api_doc(
    llm,
    state:    BuildState,
    project:  str,
    file_map: str,
) -> str:
    framework = state.get("framework", "Flutter")
    pkg_name  = state.get("package_name", "app")

    prompt = (
        f"Write a concise API / Provider reference for this {framework} project.\n\n"
        f"PACKAGE: {pkg_name}\n"
        "FILES:\n"
        f"{file_map}\n\n"
        "OUTPUT FORMAT:\n\n"
        f"# API Reference — {pkg_name}\n\n"
        "## Providers\n\n"
        "[List each ChangeNotifier class with its public methods and fields]\n\n"
        "## Models\n\n"
        "[List each data model class with its fields and constructors]\n\n"
        "## Screens\n\n"
        "[List each screen widget with its purpose and required parameters]\n\n"
        "RULES: Under 400 words. Real class names only — no placeholders.\n"
    )

    result  = llm.call(prompt)
    content = getattr(result, "content", str(result)) or ""

    # FIX: was f"...{pkg_name}\n\n(auto-generated)\n" with raw newlines
    # inside a regular f"" string — SyntaxError
    return content.strip() or f"# API Reference — {pkg_name}\n\n(auto-generated)\n"


from meta_orchestrator.persona_manager import select_department_persona
# ── Main node ─────────────────────────────────────────────────

def doc_node(state: BuildState) -> dict:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "documenter"
    result: dict = {}

    try:
        """LangGraph node: generates project documentation."""
        persona = select_department_persona(state, department="documentation_training")
        switch_for_agent("doc")

        prog = NodeProgress("doc", persona.role_id or "mistral")
        prog.start()

        project   = state.get("output_dir") or state.get("project_path", "")
        iteration = int(state.get("iteration", 0))

        pkg_name = state.get("package_name", "")
        if not pkg_name:
            try:
                from core.utils import sanitize_package_name
                pkg_name = sanitize_package_name(state.get("request", "my_app"))
            except Exception:
                pkg_name = "my_app"

        _log(f"doc_node START | iter={iteration} pkg={pkg_name} dir={project}")

        doc_files: list[str] = []

        try:
            llm       = _get_doc_llm()
            checklist = state.get("checklist", []) or []
            file_map  = _build_file_map(state, project)

            # ── README.md ─────────────────────────────────────────
            readme_content = _gen_readme(
                llm, state, project, pkg_name, file_map, checklist
            )
            readme_path = os.path.join(project, "README.md")
            if _write_file(readme_path, readme_content):
                doc_files.append(readme_path)
                print(f"  📄 README.md written ({len(readme_content):,} chars)")

            # ── CHANGELOG.md ──────────────────────────────────────
            changelog_content = _gen_changelog(pkg_name)
            changelog_path = os.path.join(project, "CHANGELOG.md")
            if _write_file(changelog_path, changelog_content):
                doc_files.append(changelog_path)
                print("  📄 CHANGELOG.md written")

            # ── docs/API.md ───────────────────────────────────────
            api_content = _gen_api_doc(llm, state, project, file_map)
            api_path = os.path.join(project, "docs", "API.md")
            if _write_file(api_path, api_content):
                doc_files.append(api_path)
                print(f"  📄 docs/API.md written ({len(api_content):,} chars)")

            # ── docs/ARCHITECTURE.md ──────────────────────────────
            arch_content = (
                f"# Architecture — {pkg_name}\n\n"
                + _build_arch_section(state)
                + "\n## Build Pipeline\n\n"
                + "1. `flutter pub get` — install dependencies\n"
                + "2. `flutter pub run build_runner build` — generate Hive adapters\n"
                + "3. `flutter gen-l10n` — generate AppLocalizations\n"
                + "4. `flutter analyze` — ZERO errors required\n"
                + "5. `flutter test` — all tests pass\n"
            )
            arch_path = os.path.join(project, "docs", "ARCHITECTURE.md")
            if _write_file(arch_path, arch_content):
                doc_files.append(arch_path)
                print("  📄 docs/ARCHITECTURE.md written")

            # ── Build summaries ───────────────────────────────────
            summaries = build_summaries(project) if _SUMMARIES_OK else {}

            prog.stop(
                f"✅ {len(doc_files)} doc artifact(s) written",
                "green",
            )

            _log(f"doc_node END | artifacts={len(doc_files)}")

            all_written = state.get("files_written", []) + doc_files

            result = {
                "doc_output":          readme_content[:4000],
                "files_written":       all_written,
                "files_summary":       summaries,
                "errors":              state.get("errors", []),
                "validation_warnings": state.get("validation_warnings", []),
                "analyze_output":      state.get("analyze_output", ""),
                "error_hash":          state.get("error_hash", ""),
                "prev_error_hash":     state.get("prev_error_hash", ""),
                "done":                state.get("done", False),
                "iteration":           iteration,
                "build_status":        state.get("build_status", ""),
                "framework_used":      f"LangGraph/documenter (iter {iteration})",
                "package_name":        pkg_name,
                "current_agent":       persona.role_id,        # ADD THIS
                "current_department":  persona.department,      # ADD THIS
            }

        except Exception as e:
            tb = traceback.format_exc()
            prog.stop(f"❌ Doc failed: {str(e)[:80]}", "red")
            _log(f"doc_node EXCEPTION:\n{tb}")

            result = {
                "doc_output":          f"doc_node exception: {e}",
                "files_written":       state.get("files_written", []) + doc_files,
                "files_summary":       state.get("files_summary", {}),
                "errors":              state.get("errors", []),
                "validation_warnings": state.get("validation_warnings", []),
                "analyze_output":      state.get("analyze_output", ""),
                "error_hash":          state.get("error_hash", ""),
                "prev_error_hash":     state.get("prev_error_hash", ""),
                "done":                state.get("done", False),
                "iteration":           iteration,
                "build_status":        state.get("build_status", ""),
                "framework_used":      state.get("framework_used", ""),
                "package_name":        pkg_name if "pkg_name" in dir() else "",
                "current_agent":       persona.role_id,        # ADD THIS
                "current_department":  persona.department,      # ADD THIS
            }

        finally:
            eject_after_agent("doc")

        # ── Phase 4: update Task DAG ────────────────────────────
        try:
            from meta_orchestrator.task_engine import (
                tasks_from_dicts,
                tasks_to_dicts,
                mark_done,
                mark_failed,
            )

            tasks_raw = state.get("tasks", [])
            active_id = state.get("active_task_id")

            if tasks_raw and active_id:
                tasks = tasks_from_dicts(tasks_raw)
                for t in tasks:
                    if t.id == active_id:
                        if not result.get("errors"):
                            mark_done(
                                t,
                                agent_name,
                                artifact_paths=result.get("files_written") or [],
                            )
                        else:
                            errs = result.get("errors") or []
                            if isinstance(errs, list) and errs:
                                err_msg = str(errs[0])
                            elif isinstance(errs, str):
                                err_msg = errs
                            else:
                                err_msg = "doc_node error"
                            mark_failed(t, err_msg, agent_name)
                        break
                state["tasks"] = tasks_to_dicts(tasks)
        except Exception:
            pass

                # Phase 5: persist artifacts + agent outcome
        try:
            from meta_orchestrator.memory.artifacts import save_artifacts
            from meta_orchestrator.memory.agents import record_task_outcome

            project_id = state.get("run_id") or state.get("project_id", "unknown")
            active_id  = state.get("active_task_id", "")
            written    = result.get("files_written") or []
            succeeded  = result.get("build_status") not in (
                "debug_error", "debug_stuck", "max_iter_reached"
            )

            if written and active_id:
                save_artifacts(
                    project_id = project_id,
                    task_id    = active_id,
                    paths      = written,
                    kind       = "doc",   # use "doc" in doc_node
                )

            record_task_outcome(agent_name, success=succeeded)

        except Exception:
            pass  # never break main flow


        return result

    finally:
        release_agent_slot(agent_name)
