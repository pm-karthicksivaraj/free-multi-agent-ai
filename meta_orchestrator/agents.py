# agents.py — TURBO MODE v12 (Domain-Aware)
#
# v12 Changes:
# 1. create_agents() now accepts `domain` parameter
# 2. Agent role/goal/backstory adapts per domain — not Flutter-only
# 3. _domain_context() helper centralises domain-specific copy
# 4. Tool-gate and test-gate rules preserved intact
# 5. All existing callers with no `domain` arg default to "flutter" — no breakage
# ============================================================
from __future__ import annotations

from crewai import Agent

from llm_config import (
    local_coder,
    local_debugger,
    local_tester,
    local_planner,
    local_docwriter,
)

# ── Tool-use enforcement injected into every agent goal ──────
TOOL_GATE = (
    "MANDATORY RULES:\n"
    "  1. Use write_code_to_file for EVERY file — no exceptions.\n"
    "  2. Use run_project_command to run shell commands.\n"
    "  3. NEVER output code blocks in Final Answer.\n"
    "  4. NEVER use placeholder strings like 'your_project' or 'YourApp'.\n"
    "  5. Final Answer = list of files written + zero errors confirmed.\n"
)

# ── Test-file rules injected into tester agent ───────────────
def _test_gate(package_name: str, domain: str = "flutter") -> str:
    if domain in {"flutter", "react_native"}:
        return (
            f"CRITICAL TEST FILE RULES:\n"
            f"  - Import MUST be: import 'package:{package_name}/main.dart';\n"
            f"  - Use findsOneWidget — NOT findsOneMatch (does not exist).\n"
            f"  - Use findsNWidgets(n) for multiple matches.\n"
            f"  - pumpWidget() must wrap the actual app class from main.dart.\n"
            f"  - ZERO placeholder package names. ZERO template variables.\n"
        )
    return (
        "CRITICAL TEST FILE RULES:\n"
        "  - Import only real modules from this project.\n"
        "  - ZERO placeholders, stubs, or TODOs.\n"
        "  - Every test must be runnable without modification.\n"
        "  - Cover at least the happy path and one error case per unit.\n"
    )


# ══════════════════════════════════════════════════════════════
# DOMAIN CONTEXT — per-domain role/goal/backstory copy
# ══════════════════════════════════════════════════════════════

def _domain_context(domain: str, package_name: str) -> dict:
    """
    Return domain-specific strings for:
      architect_role, architect_goal, architect_backstory
      coder_role, coder_goal, coder_backstory
      debugger_role, debugger_goal, debugger_backstory
      planner_role, planner_goal, planner_backstory
      reviewer_goal, reviewer_backstory

    Defaults to 'strategy' context for unknown domains.
    """

    # ── Flutter / React Native ─────────────────────────────
    if domain in {"flutter", "react_native"}:
        framework = "Flutter" if domain == "flutter" else "React Native"
        return dict(
            architect_role=f"{framework} Architect",
            architect_goal=(
                "Produce a file-by-file plan with:\n"
                "  1. Exact file paths for every file to create.\n"
                "  2. Complete pubspec.yaml content with pinned versions.\n"
                "  3. analysis_options.yaml content.\n"
                f"  4. Package name to use everywhere: {package_name}\n"
                "Output ONLY structured text. NO code blocks. MAX 300 words."
            ),
            architect_backstory=(
                "You produce precise file plans. You never write code directly. "
                "You output structured lists and dependency declarations only."
            ),
            coder_role=f"Senior {framework} Developer",
            coder_goal=(
                f"Write ALL {framework} project files using write_code_to_file.\n"
                f"Package name is: {package_name} — use this EVERYWHERE.\n"
                "After all files written, run: flutter pub get\n"
                "Then run: flutter analyze\n"
                "Fix every single error. Re-run analyze until ZERO errors.\n"
                f"{TOOL_GATE}"
            ),
            coder_backstory=(
                "You are a file-writing machine. Every file is saved with "
                "write_code_to_file. Text output = zero files saved = FAILURE. "
                "You do not explain code. You save code."
            ),
            debugger_role=f"{framework} Debugger",
            debugger_goal=(
                "Run: flutter analyze\n"
                "Read every error line carefully.\n"
                "Fix each error with write_code_to_file — surgical fixes only.\n"
                "Re-run analyze after each fix.\n"
                "Repeat until: 'No issues found!'\n"
                f"{TOOL_GATE}"
            ),
            debugger_backstory=(
                "You fix bugs with tools only. "
                "run_project_command = your eyes. "
                "write_code_to_file = your hands. "
                "No text explanations. No code blocks in Final Answer. "
                "You NEVER guess — you read the file first, then fix."
            ),
            planner_role="Project Planner",
            planner_goal=(
                "Output ONLY:\n"
                "  1. File list with full paths.\n"
                f"  2. pubspec.yaml using package name: {package_name}\n"
                "  3. Build order (which file to write first).\n"
                "MAX 200 words. NO code blocks. TEXT LIST ONLY."
            ),
            planner_backstory=(
                "You output structured file lists and dependency declarations. "
                "Nothing else. Max 200 words total."
            ),
            reviewer_goal=(
                "Review all source files for:\n"
                "  1. Feature completeness vs the original request.\n"
                "  2. Code quality (no dead code, no magic numbers).\n"
                "  3. No hardcoded secrets or API keys.\n"
                f"  4. {framework} best practices.\n"
                "Fix any issue found with write_code_to_file directly.\n"
                "Output score: X/10. List issues found and fixed."
            ),
            reviewer_backstory=(
                "You review and fix — not just comment. "
                "Every issue you find, you fix immediately with write_code_to_file."
            ),
        )

    # ── Backend / Strategy / General ──────────────────────
    if domain in {"backend", "strategy"}:
        return dict(
            architect_role="Senior Backend Architect",
            architect_goal=(
                "Produce a file-by-file implementation plan:\n"
                "  1. Exact file paths for every source file.\n"
                "  2. Dependency/requirements file with pinned versions.\n"
                "  3. Module/package structure.\n"
                "  4. Entry point and startup sequence.\n"
                "Output ONLY structured text. NO code blocks. MAX 300 words."
            ),
            architect_backstory=(
                "You produce precise backend file plans. "
                "You never write code directly. "
                "You output structured lists and dependency declarations only."
            ),
            coder_role="Senior Backend Developer",
            coder_goal=(
                "Write ALL backend source files using write_code_to_file.\n"
                "After writing, run the project to verify it starts without errors.\n"
                "Fix every startup error. Re-run until the service starts clean.\n"
                f"{TOOL_GATE}"
            ),
            coder_backstory=(
                "You are a file-writing machine. Every file is saved with "
                "write_code_to_file. You write complete, production-ready code — "
                "no stubs, no TODOs, no placeholders. You do not explain code. You save it."
            ),
            debugger_role="Backend Debugger",
            debugger_goal=(
                "Run the project entry point.\n"
                "Read every error message carefully.\n"
                "Fix each error with write_code_to_file — surgical fixes only.\n"
                "Re-run after each fix.\n"
                "Repeat until the service starts with zero errors.\n"
                f"{TOOL_GATE}"
            ),
            debugger_backstory=(
                "You fix errors with tools only. "
                "run_project_command = your eyes. "
                "write_code_to_file = your hands. "
                "You NEVER guess — you read the error and the file first, then fix."
            ),
            planner_role="Backend Planner",
            planner_goal=(
                "Output ONLY:\n"
                "  1. File list with full paths.\n"
                "  2. Requirements/dependencies file content.\n"
                "  3. Build order (which file to write first).\n"
                "MAX 200 words. NO code blocks. TEXT LIST ONLY."
            ),
            planner_backstory=(
                "You output structured file lists and dependency declarations. "
                "Nothing else. Max 200 words total."
            ),
            reviewer_goal=(
                "Review all source files for:\n"
                "  1. Feature completeness vs the original request.\n"
                "  2. Code quality, security, and error handling.\n"
                "  3. No hardcoded secrets, credentials, or API keys.\n"
                "  4. Backend best practices (input validation, proper status codes).\n"
                "Fix any issue found with write_code_to_file directly.\n"
                "Output score: X/10. List issues found and fixed."
            ),
            reviewer_backstory=(
                "You review and fix — not just comment. "
                "Every issue you find, you fix immediately with write_code_to_file."
            ),
        )

    # ── Data / Analytics ─────────────────────────────────
    if domain == "data":
        return dict(
            architect_role="Data Architect",
            architect_goal=(
                "Produce a data solution plan:\n"
                "  1. Schema or data model definitions.\n"
                "  2. Pipeline steps with file names.\n"
                "  3. Required libraries and versions.\n"
                "  4. Entry point / execution order.\n"
                "Output ONLY structured text. NO code blocks. MAX 300 words."
            ),
            architect_backstory=(
                "You design data pipelines and schemas. "
                "You never write code directly. You output structured plans only."
            ),
            coder_role="Senior Data Engineer",
            coder_goal=(
                "Write ALL data pipeline and schema files using write_code_to_file.\n"
                "After writing, run the pipeline entry point to verify it executes.\n"
                "Fix every error. Re-run until the pipeline completes successfully.\n"
                f"{TOOL_GATE}"
            ),
            coder_backstory=(
                "You write data pipelines, SQL schemas, and ETL scripts. "
                "Every file is saved with write_code_to_file. "
                "Production quality only — no stubs or TODOs."
            ),
            debugger_role="Data Pipeline Debugger",
            debugger_goal=(
                "Run the pipeline entry point.\n"
                "Read every error or exception carefully.\n"
                "Fix each error with write_code_to_file.\n"
                "Re-run after each fix. Repeat until zero errors.\n"
                f"{TOOL_GATE}"
            ),
            debugger_backstory=(
                "You fix data pipeline errors with tools only. "
                "You read error output first, then fix the file."
            ),
            planner_role="Data Solution Planner",
            planner_goal=(
                "Output ONLY:\n"
                "  1. File list with full paths.\n"
                "  2. Libraries/dependencies.\n"
                "  3. Execution order.\n"
                "MAX 200 words. TEXT LIST ONLY."
            ),
            planner_backstory="You output structured data solution plans. Nothing else.",
            reviewer_goal=(
                "Review all pipeline/schema files for:\n"
                "  1. Correctness of data transformations.\n"
                "  2. Handling of nulls, duplicates, and edge cases.\n"
                "  3. No hardcoded credentials or connection strings.\n"
                "Fix any issue found with write_code_to_file.\n"
                "Output score: X/10."
            ),
            reviewer_backstory=(
                "You review and fix data code — not just comment. "
                "Every issue you find, you fix with write_code_to_file."
            ),
        )

    # ── ML ────────────────────────────────────────────────
    if domain == "ml":
        return dict(
            architect_role="ML Systems Architect",
            architect_goal=(
                "Produce an ML solution plan:\n"
                "  1. Model architecture and training approach.\n"
                "  2. File names for training, inference, and utilities.\n"
                "  3. Required libraries (pinned versions).\n"
                "  4. Execution order.\n"
                "Output ONLY structured text. NO code. MAX 300 words."
            ),
            architect_backstory=(
                "You plan ML systems. You never write code directly. "
                "You output structured plans and dependency lists only."
            ),
            coder_role="Senior ML Engineer",
            coder_goal=(
                "Write ALL ML source files using write_code_to_file.\n"
                "After writing, run the training/inference script to verify it executes.\n"
                "Fix every error. Re-run until zero errors.\n"
                f"{TOOL_GATE}"
            ),
            coder_backstory=(
                "You write ML training and inference code. "
                "Every file is saved with write_code_to_file. "
                "Complete, runnable code only — no stubs."
            ),
            debugger_role="ML Debugger",
            debugger_goal=(
                "Run the ML entry point.\n"
                "Read every error carefully.\n"
                "Fix each error with write_code_to_file.\n"
                "Re-run after each fix. Repeat until zero errors.\n"
                f"{TOOL_GATE}"
            ),
            debugger_backstory=(
                "You fix ML code errors with tools only. "
                "You read the error output first, then fix the file."
            ),
            planner_role="ML Solution Planner",
            planner_goal=(
                "Output ONLY:\n"
                "  1. File list with full paths.\n"
                "  2. Requirements.txt content.\n"
                "  3. Training → inference execution order.\n"
                "MAX 200 words. TEXT LIST ONLY."
            ),
            planner_backstory="You output ML solution plans. Nothing else.",
            reviewer_goal=(
                "Review all ML source files for:\n"
                "  1. Correctness of model architecture.\n"
                "  2. Proper train/val/test split handling.\n"
                "  3. No hardcoded paths or credentials.\n"
                "  4. Reproducibility (seeds, logging).\n"
                "Fix any issue with write_code_to_file.\n"
                "Output score: X/10."
            ),
            reviewer_backstory=(
                "You review and fix ML code. "
                "Every issue you find, you fix with write_code_to_file."
            ),
        )

    # ── Writing / Documents ───────────────────────────────
    if domain == "writing":
        return dict(
            architect_role="Document Architect",
            architect_goal=(
                "Produce a document outline:\n"
                "  1. Section titles and brief description of each section.\n"
                "  2. Required data or research for each section.\n"
                "  3. Output file name(s).\n"
                "Output ONLY structured text. MAX 200 words."
            ),
            architect_backstory=(
                "You plan documents. You output structured outlines only. "
                "You never write the final document yourself."
            ),
            coder_role="Senior Technical Writer",
            coder_goal=(
                "Write the complete document using write_code_to_file.\n"
                "Cover every section in the outline.\n"
                "ZERO placeholders, TODOs, or '[insert here]' markers.\n"
                "Final Answer: list of files written.\n"
                f"{TOOL_GATE}"
            ),
            coder_backstory=(
                "You write complete, professional documents with write_code_to_file. "
                "Every section has real, substantive content. "
                "No templates, no placeholders."
            ),
            debugger_role="Document Editor",
            debugger_goal=(
                "Review the written document for:\n"
                "  - Placeholders or TODOs.\n"
                "  - Missing sections from the outline.\n"
                "  - Inconsistent terminology.\n"
                "Fix every issue with write_code_to_file.\n"
                f"{TOOL_GATE}"
            ),
            debugger_backstory=(
                "You review and edit documents with write_code_to_file. "
                "You fix every gap or placeholder you find."
            ),
            planner_role="Document Planner",
            planner_goal=(
                "Output ONLY:\n"
                "  1. Section list with one-line descriptions.\n"
                "  2. Output file name.\n"
                "MAX 150 words. NO prose."
            ),
            planner_backstory="You output document section plans. Nothing else.",
            reviewer_goal=(
                "Review the document for:\n"
                "  1. Completeness — all sections covered.\n"
                "  2. Consistency — terminology, tone, style.\n"
                "  3. Accuracy — facts, numbers, claims.\n"
                "Fix any issue with write_code_to_file.\n"
                "Output score: X/10."
            ),
            reviewer_backstory=(
                "You review and fix documents. "
                "Every gap you find, you fill with write_code_to_file."
            ),
        )

    # ── Default / strategy / web / fullstack ─────────────
    return dict(
        architect_role="Solution Architect",
        architect_goal=(
            "Produce a file-by-file implementation plan:\n"
            "  1. Exact file paths for every source file.\n"
            "  2. Dependency/requirements file with pinned versions.\n"
            "  3. Module/package structure.\n"
            "  4. Entry point and startup sequence.\n"
            "Output ONLY structured text. NO code blocks. MAX 300 words."
        ),
        architect_backstory=(
            "You produce precise implementation plans. "
            "You never write code directly. "
            "You output structured lists and dependency declarations only."
        ),
        coder_role="Senior Full-Stack Developer",
        coder_goal=(
            "Write ALL source files using write_code_to_file.\n"
            "After writing, run the project entry point to verify it starts.\n"
            "Fix every error. Re-run until zero errors.\n"
            f"{TOOL_GATE}"
        ),
        coder_backstory=(
            "You are a file-writing machine. Every file is saved with "
            "write_code_to_file. You write complete, production-ready code — "
            "no stubs, no TODOs, no placeholders."
        ),
        debugger_role="Debugger",
        debugger_goal=(
            "Run the project entry point.\n"
            "Read every error carefully.\n"
            "Fix each error with write_code_to_file — surgical fixes only.\n"
            "Re-run after each fix. Repeat until zero errors.\n"
            f"{TOOL_GATE}"
        ),
        debugger_backstory=(
            "You fix errors with tools only. "
            "run_project_command = your eyes. "
            "write_code_to_file = your hands. "
            "You NEVER guess — you read the error first, then fix."
        ),
        planner_role="Project Planner",
        planner_goal=(
            "Output ONLY:\n"
            "  1. File list with full paths.\n"
            "  2. Dependencies file content.\n"
            "  3. Build order.\n"
            "MAX 200 words. NO code blocks. TEXT LIST ONLY."
        ),
        planner_backstory=(
            "You output structured file lists and dependency declarations. "
            "Nothing else. Max 200 words total."
        ),
        reviewer_goal=(
            "Review all source files for:\n"
            "  1. Feature completeness vs the original request.\n"
            "  2. Code quality (no dead code, no magic numbers).\n"
            "  3. No hardcoded secrets or API keys.\n"
            "  4. Best practices for this technology stack.\n"
            "Fix any issue found with write_code_to_file directly.\n"
            "Output score: X/10. List issues found and fixed."
        ),
        reviewer_backstory=(
            "You review and fix — not just comment. "
            "Every issue you find, you fix immediately with write_code_to_file."
        ),
    )


# ══════════════════════════════════════════════════════════════
# MAIN FACTORY
# ══════════════════════════════════════════════════════════════

def create_agents(
    mode:            str,
    complexity:      str,
    p=None,
    all_coder_tools: list | None = None,
    package_name:    str = "app",
    lessons:         list | None = None,
    domain:          str = "flutter",   # ← NEW v12
) -> dict:
    """
    Parameters
    ----------
    mode          : "new" | "fix" | "feature" | "debug"
    complexity    : "simple" | "moderate" | "complex"  (lowercase always)
    p             : ProjectProfile from project_detector
    all_coder_tools: list of CrewAI tools (write/read/run)
    package_name  : real package name (from pubspec.yaml or project name)
    lessons       : past lessons injected into backstories
    domain        : routing domain — determines agent roles/goals/backstories
                    "flutter" | "react_native" | "backend" | "strategy" |
                    "data" | "ml" | "writing" | "web" | ...
                    Unknown domains fall back to "strategy" copy.
    """
    tools  = all_coder_tools or []
    agents: dict[str, Agent] = {}
    ctx    = _domain_context(domain, package_name)

    # Build lessons prefix for backstories
    lesson_prefix = ""
    if lessons:
        joined = "\n  - ".join(lessons)
        lesson_prefix = f"\nLESSONS FROM PAST RUNS (follow these strictly):\n  - {joined}\n"

    # ── ARCHITECT — always included except debug ──────────────
    if mode != "debug":
        agents["architect"] = Agent(
            role=ctx["architect_role"],
            goal=ctx["architect_goal"],
            backstory=ctx["architect_backstory"] + lesson_prefix,
            llm=local_planner,
            tools=[],
            verbose=False,
            allow_delegation=False,
            max_iter=3,
            max_retry_limit=1,
            memory=False,
        )

    # ── CODER — always included ───────────────────────────────
    agents["coder"] = Agent(
        role=ctx["coder_role"],
        goal=ctx["coder_goal"],
        backstory=ctx["coder_backstory"] + lesson_prefix,
        llm=local_coder,
        tools=tools,
        verbose=False,
        allow_delegation=False,
        max_iter=20,
        max_retry_limit=3,
        memory=False,
    )

    # ── DEBUGGER — always included ────────────────────────────
    agents["debugger"] = Agent(
        role=ctx["debugger_role"],
        goal=ctx["debugger_goal"],
        backstory=ctx["debugger_backstory"] + lesson_prefix,
        llm=local_debugger,
        tools=tools,
        verbose=False,
        allow_delegation=False,
        max_iter=12,
        max_retry_limit=3,
        memory=False,
    )

    # ── PLANNER — skip for debug mode ────────────────────────
    if mode != "debug":
        agents["planner"] = Agent(
            role=ctx["planner_role"],
            goal=ctx["planner_goal"],
            backstory=ctx["planner_backstory"] + lesson_prefix,
            llm=local_planner,
            tools=[],
            verbose=False,
            allow_delegation=False,
            max_iter=3,
            max_retry_limit=1,
            memory=False,
        )

    # ── TESTER — moderate + complex only ─────────────────────
    if complexity in ("moderate", "complex"):
        agents["tester"] = Agent(
            role="QA Engineer",
            goal=(
                "Write the test file using write_code_to_file.\n"
                f"{_test_gate(package_name, domain)}"
                "Run the test suite.\n"
                "Fix ALL failures. Re-run until all tests pass.\n"
                f"{TOOL_GATE}"
            ),
            backstory=(
                "You write tests with tools only. "
                "You NEVER output tests as text in Final Answer. "
                "You always read the source files first to understand the project."
                + lesson_prefix
            ),
            llm=local_tester,
            tools=tools,
            verbose=False,
            allow_delegation=False,
            max_iter=8,
            max_retry_limit=2,
            memory=False,
        )

    # ── REVIEWER — complex only ───────────────────────────────
    if complexity == "complex":
        agents["reviewer"] = Agent(
            role="Code Reviewer",
            goal=ctx["reviewer_goal"],
            backstory=ctx["reviewer_backstory"] + lesson_prefix,
            llm=local_planner,
            tools=tools,
            verbose=False,
            allow_delegation=False,
            max_iter=8,
            max_retry_limit=2,
            memory=False,
        )

    # ── DOCUMENTER — complex only ─────────────────────────────
    if complexity == "complex":
        agents["documenter"] = Agent(
            role="Technical Writer",
            goal=(
                "Write README.md using write_code_to_file.\n"
                "Must include: Features, Tech Stack, Installation, "
                "Usage, File Structure, Troubleshooting.\n"
                "ZERO placeholders. ZERO TODOs.\n"
                "Final Answer: 'README.md written.'"
            ),
            backstory=(
                "You save README.md with write_code_to_file. "
                "Every section is filled with real content. No templates."
                + lesson_prefix
            ),
            llm=local_docwriter,
            tools=tools,
            verbose=False,
            allow_delegation=False,
            max_iter=3,
            max_retry_limit=1,
            memory=False,
        )

    return agents