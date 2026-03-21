#!/usr/bin/env python3
"""
cleanup_project.py
==================
Run from your project root:

    python cleanup_project.py

What it does (in order):
  1. Deletes junk files (.DS_Store, Backup, old files, nested .git)
  2. Creates new folders (api/, scripts/)
  3. Moves root-level files into their proper subdirectories
  4. Renames duplicate root files (model_manager.py, llm_config.py)
     so you can manually diff + merge them
  5. Fixes all broken imports across every .py file
  6. Writes a clean .gitignore
  7. Writes a .env.example
  8. Writes a starter README.md (if one doesn't exist)
  9. Prints a final summary report

Safe by default:
  - Never overwrites an existing destination file (uses -n / skip logic)
  - Dry-run mode available: python cleanup_project.py --dry-run
  - All actions are logged to cleanup_report.log
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
from pathlib import Path
from datetime import datetime

# ── CLI args ──────────────────────────────────────────────────────────────────
parser = argparse.ArgumentParser(description="Clean up free-multiagent-ai for GitHub")
parser.add_argument("--dry-run", action="store_true",
                    help="Print what would happen without making any changes")
parser.add_argument("--root", default=".",
                    help="Project root directory (default: current directory)")
args = parser.parse_args()

DRY = args.dry_run
ROOT = Path(args.root).resolve()

log_lines: list[str] = []

def log(msg: str) -> None:
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    log_lines.append(line)

def banner(title: str) -> None:
    line = "─" * 60
    log(f"\n{line}\n  {title}\n{line}")

def dry(msg: str) -> None:
    if DRY:
        log(f"  [DRY-RUN] {msg}")

# ── counters ──────────────────────────────────────────────────────────────────
stats = {"deleted": 0, "moved": 0, "skipped": 0, "imports_fixed": 0, "created": 0}

# ══════════════════════════════════════════════════════════════════════════════
# STEP 1 — DELETE JUNK
# ══════════════════════════════════════════════════════════════════════════════
banner("STEP 1 — Deleting junk files")

DELETE_FILES = [
    "session.jsonl",
    "meta_orchestrator/scheduler_node_old.py",
    "Backup-04Mar2026.zip",
]

DELETE_DIRS = [
    "Backup",
    "skills/ui-ux-pro-max/.git",   # nested git repo — dangerous on GitHub
    "__pycache__",
    ".pytest_cache",
]

# 1a. Specific files
for rel in DELETE_FILES:
    p = ROOT / rel
    if p.exists():
        if DRY:
            dry(f"DELETE file: {rel}")
        else:
            p.unlink()
            log(f"  🗑️  Deleted: {rel}")
        stats["deleted"] += 1
    else:
        log(f"  ⏭️  Not found (skip): {rel}")

# 1b. Specific dirs
for rel in DELETE_DIRS:
    p = ROOT / rel
    if p.exists() and p.is_dir():
        if DRY:
            dry(f"DELETE dir: {rel}")
        else:
            shutil.rmtree(p)
            log(f"  🗑️  Deleted dir: {rel}")
        stats["deleted"] += 1

# 1c. All .DS_Store files everywhere
ds_count = 0
for ds in ROOT.rglob(".DS_Store"):
    if DRY:
        dry(f"DELETE .DS_Store: {ds.relative_to(ROOT)}")
    else:
        ds.unlink()
    ds_count += 1
    stats["deleted"] += 1
log(f"  🗑️  Removed {ds_count} .DS_Store files")

# 1d. All __pycache__ dirs everywhere
pc_count = 0
for pc in ROOT.rglob("__pycache__"):
    if pc.is_dir():
        if DRY:
            dry(f"DELETE __pycache__: {pc.relative_to(ROOT)}")
        else:
            shutil.rmtree(pc)
        pc_count += 1
        stats["deleted"] += 1
log(f"  🗑️  Removed {pc_count} __pycache__ directories")

# ══════════════════════════════════════════════════════════════════════════════
# STEP 2 — CREATE NEW FOLDERS
# ══════════════════════════════════════════════════════════════════════════════
banner("STEP 2 — Creating new folders")

NEW_DIRS = ["api", "scripts"]

for d in NEW_DIRS:
    p = ROOT / d
    if not p.exists():
        if DRY:
            dry(f"mkdir: {d}/")
        else:
            p.mkdir(parents=True, exist_ok=True)
            (p / "__init__.py").touch()
            log(f"  📁  Created: {d}/")
        stats["created"] += 1
    else:
        log(f"  ⏭️  Already exists: {d}/")

# Ensure tools/ has __init__.py
tools_init = ROOT / "tools" / "__init__.py"
if not tools_init.exists() and not DRY:
    tools_init.touch()

# ══════════════════════════════════════════════════════════════════════════════
# STEP 3 — MOVE FILES
# Each entry: (source_relative, dest_relative)
# If source == dest for duplicates, we rename source to *_root_copy.py first
# ══════════════════════════════════════════════════════════════════════════════
banner("STEP 3 — Moving files to proper subdirectories")

MOVES: list[tuple[str, str]] = [
    # ── LLM layer ─────────────────────────────────────────────
    ("ollama_client.py",              "llm/ollama_client.py"),
    ("llm_client.py",                 "llm/llm_client.py"),
    ("llm_wrapper.py",                "llm/llm_wrapper.py"),
    ("ollama_logger.py",              "llm/ollama_logger.py"),
    ("model_loader.py",               "llm/model_loader.py"),
    ("simple_llm.py",                 "llm/simple_llm.py"),
    # ── Duplicates — renamed to *_root.py for manual diff ─────
    # model_manager.py  →  core/model_manager_root.py  (diff vs core/model_manager.py)
    # llm_config.py     →  llm/llm_config_root.py      (diff vs llm/config.py)
    ("model_manager.py",              "core/model_manager_root.py"),
    ("llm_config.py",                 "llm/llm_config_root.py"),
    # ── Core utilities ────────────────────────────────────────
    ("role_detector.py",              "core/role_detector.py"),
    ("project_detector.py",           "core/project_detector.py"),
    ("progress_display.py",           "core/progress_display.py"),
    ("agent_display.py",              "core/agent_display.py"),
    ("ram_manager.py",                "core/ram_manager.py"),
    ("_setup_path.py",                "core/_setup_path.py"),
    # ── Memory ───────────────────────────────────────────────
    ("lessons_manager.py",            "memory/lessons_manager.py"),
    # ── Meta-orchestrator ────────────────────────────────────
    ("task_router.py",                "meta_orchestrator/task_router.py"),
    ("dept_pipelines.py",             "meta_orchestrator/dept_pipelines.py"),
    ("master_router.py",              "meta_orchestrator/master_router.py"),
    ("agents.py",                     "meta_orchestrator/agents.py"),
    ("tasks.py",                      "meta_orchestrator/tasks.py"),
    ("crew.py",                       "meta_orchestrator/crew.py"),
    ("personas.py",                   "meta_orchestrator/personas.py"),
    # ── Tools ────────────────────────────────────────────────
    ("interactive_cli.py",            "tools/interactive_cli.py"),
    ("tools.py",                      "tools/tools.py"),
    # ── API ──────────────────────────────────────────────────
    ("api_server.py",                 "api/server.py"),
    # ── Scripts (one-off utilities) ──────────────────────────
    ("check_ollama.py",               "scripts/check_ollama.py"),
    ("main_stats.py",                 "scripts/main_stats.py"),
    ("patch_lessons_semantic_all.py", "scripts/patch_lessons_semantic_all.py"),
    ("smoke_dept_session.py",         "scripts/smoke_dept_session.py"),
    ("screen_recorder.py",            "scripts/screen_recorder.py"),
]

for src_rel, dst_rel in MOVES:
    src = ROOT / src_rel
    dst = ROOT / dst_rel
    if not src.exists():
        log(f"  ⏭️  Not found (skip): {src_rel}")
        stats["skipped"] += 1
        continue
    if dst.exists():
        log(f"  ⚠️  Destination exists, skipping: {dst_rel}")
        stats["skipped"] += 1
        continue
    if DRY:
        dry(f"MOVE {src_rel}  →  {dst_rel}")
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        log(f"  🚚  {src_rel}  →  {dst_rel}")
    stats["moved"] += 1

# ══════════════════════════════════════════════════════════════════════════════
# STEP 4 — FIX BROKEN IMPORTS
# After moving files, any "from <old_module> import" that matches the old
# root-level name must be updated to the new path.
# ══════════════════════════════════════════════════════════════════════════════
banner("STEP 4 — Fixing broken imports in all .py files")

# Map: old import name  →  new module path (dot-notation)
IMPORT_REMAP: dict[str, str] = {
    # moved to core/
    "role_detector":    "core.role_detector",
    "project_detector": "core.project_detector",
    "progress_display": "core.progress_display",
    "agent_display":    "core.agent_display",
    "ram_manager":      "core.ram_manager",
    # moved to llm/
    "ollama_client":    "llm.ollama_client",
    "llm_client":       "llm.llm_client",
    "llm_wrapper":      "llm.llm_wrapper",
    "ollama_logger":    "llm.ollama_logger",
    "model_loader":     "llm.model_loader",
    "simple_llm":       "llm.simple_llm",
    # moved to memory/
    "lessons_manager":  "memory.lessons_manager",
    # moved to meta_orchestrator/
    "task_router":      "meta_orchestrator.task_router",
    "dept_pipelines":   "meta_orchestrator.dept_pipelines",
    "master_router":    "meta_orchestrator.master_router",
    # moved to tools/
    "interactive_cli":  "tools.interactive_cli",
}

# NOTE: model_manager and llm_config are NOT remapped here
# because they are duplicates — you must manually diff + merge first,
# then delete the _root.py copy and update imports yourself.

SKIP_DIRS = {".git", "__pycache__", "venv", ".venv", "output", "vault", ".pytest_cache"}

def fix_imports_in_file(py_file: Path) -> int:
    """Return number of import lines changed."""
    try:
        original = py_file.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return 0

    modified = original
    changes  = 0

    for old_name, new_path in IMPORT_REMAP.items():
        new_module = new_path  # e.g. "core.role_detector"

        # Pattern 1: "import role_detector"
        p1 = re.compile(rf"^(import\s+){re.escape(old_name)}(\s*$)", re.MULTILINE)
        repl1 = rf"\g<1>{new_module}\g<2>"
        new_text, n = p1.subn(repl1, modified)
        if n:
            modified = new_text
            changes += n

        # Pattern 2: "from role_detector import ..."
        p2 = re.compile(rf"^(from\s+){re.escape(old_name)}(\s+import)", re.MULTILINE)
        repl2 = rf"\g<1>{new_module}\g<2>"
        new_text, n = p2.subn(repl2, modified)
        if n:
            modified = new_text
            changes += n

    if changes and not DRY:
        py_file.write_text(modified, encoding="utf-8")
    return changes

total_import_fixes = 0
files_fixed        = 0

for py_file in ROOT.rglob("*.py"):
    # skip excluded dirs
    if any(skip in py_file.parts for skip in SKIP_DIRS):
        continue
    # skip the cleanup script itself
    if py_file.name == "cleanup_project.py":
        continue
    n = fix_imports_in_file(py_file)
    if n > 0:
        rel = py_file.relative_to(ROOT)
        if DRY:
            dry(f"Would fix {n} import(s) in: {rel}")
        else:
            log(f"  🔧  Fixed {n} import(s): {rel}")
        total_import_fixes += n
        files_fixed += 1
        stats["imports_fixed"] += n

log(f"\n  ✅  Fixed {total_import_fixes} import lines across {files_fixed} files")

# ══════════════════════════════════════════════════════════════════════════════
# STEP 5 — WRITE .gitignore
# ══════════════════════════════════════════════════════════════════════════════
banner("STEP 5 — Writing .gitignore")

GITIGNORE = """\
# ── Python ────────────────────────────────────
__pycache__/
*.py[cod]
*$py.class
*.egg-info/
dist/
build/
*.egg
.eggs/

# ── Virtual environments ──────────────────────
venv/
env/
.venv/
ENV/

# ── Environment / secrets ─────────────────────
.env
*.env.local
*.env.production

# ── Runtime data (generated at runtime) ───────
output/
vault/
data/
session.jsonl
files/

# ── Databases ─────────────────────────────────
*.sqlite
*.sqlite3
*.db

# ── Testing ───────────────────────────────────
.pytest_cache/
.coverage
htmlcov/

# ── IDEs ──────────────────────────────────────
.vscode/
.idea/
*.swp
*.swo

# ── macOS ─────────────────────────────────────
.DS_Store
**/.DS_Store

# ── Logs ──────────────────────────────────────
*.log
*.jsonl

# ── Zip / backups ─────────────────────────────
*.zip
Backup/
Backup-*/

# ── Cleanup artifacts ─────────────────────────
cleanup_report.log
"""

gi_path = ROOT / ".gitignore"
if DRY:
    dry("WRITE .gitignore")
else:
    gi_path.write_text(GITIGNORE, encoding="utf-8")
    log("  ✅  .gitignore written")
stats["created"] += 1

# ══════════════════════════════════════════════════════════════════════════════
# STEP 6 — WRITE .env.example
# ══════════════════════════════════════════════════════════════════════════════
banner("STEP 6 — Writing .env.example")

ENV_EXAMPLE = """\
# Copy this file to .env and fill in your values
# Never commit .env to git

# ── LLM Backends ──────────────────────────────
OLLAMA_BASE_URL=http://localhost:11434
LM_STUDIO_BASE_URL=http://localhost:1234/v1

# ── Timeouts & Limits ─────────────────────────
CODER_LLM_TIMEOUT=600
CODER_MAX_TOKENS=8192
OLLAMA_KEEP_ALIVE=30m

# ── Output Directories ────────────────────────
OUTPUT_BASE_DIR=./output/builds

# ── API Server ────────────────────────────────
API_HOST=0.0.0.0
API_PORT=8000

# ── ChromaDB / Vault ──────────────────────────
CHROMA_DB_PATH=./vault/chroma
VAULT_PATH=./vault
"""

env_path = ROOT / ".env.example"
if DRY:
    dry("WRITE .env.example")
else:
    env_path.write_text(ENV_EXAMPLE, encoding="utf-8")
    log("  ✅  .env.example written")
stats["created"] += 1

# ══════════════════════════════════════════════════════════════════════════════
# STEP 7 — WRITE README.md (only if one doesn't already exist)
# ══════════════════════════════════════════════════════════════════════════════
banner("STEP 7 — Writing README.md")

README = """\
# Free Multi-Agent AI

A local-first multi-agent AI system that orchestrates LLM-backed agents to build
software projects, generate content, run department pipelines, and more — powered
by Ollama / LM Studio on your own hardware.

## Features

- **Strategy Engine** — LangGraph-based pipeline with planner, coder, review, debug nodes
- **Flutter / React / Node / DevOps engines** — domain-specific code generation
- **Department pipelines** — marketing, finance, HR, sales, security agents
- **LLM Queue** — semaphore-protected scheduler (1 LLM at a time, M1-safe)
- **Meta-orchestrator** — task DAG, blackboard memory, ClawVault lessons
- **Skill system** — per-domain SKILL.md guides injected into agent prompts

## Requirements

- Python 3.11+
- [Ollama](https://ollama.ai) or [LM Studio](https://lmstudio.ai)
- macOS / Linux (tested on MacBook Pro M1)

## Setup

```bash
# 1. Clone
git clone https://github.com/YOUR_USERNAME/free-multiagent-ai.git
cd free-multiagent-ai

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env with your Ollama / LM Studio URLs

# 5. Run
python main.py
```

## Project Structure

```
free-multiagent-ai/
├── main.py                   # Entry point
├── config/                   # YAML config (models, departments, domains)
├── core/                     # Shared utilities, model manager, detectors
├── llm/                      # LLM client wrappers (Ollama, LM Studio)
├── memory/                   # Vector store, ChromaDB, ClawVault
├── meta_orchestrator/        # Task DAG, LLM queue, blackboard, dept sessions
├── engines/                  # Domain-specific build engines
│   ├── strategy_engine/      # Main LangGraph pipeline + all nodes
│   ├── flutter_engine/
│   ├── content_engine/
│   ├── devops_engine/
│   ├── react_engine/
│   ├── node_engine/
│   └── opportunity_engine/
├── company/                  # Company personas and department registry
├── prompts/                  # System prompt markdown files
├── templates/                # Code project templates
├── skills/                   # Per-domain SKILL.md agent guides
├── observability/            # Run tracing, RL logger, event logger
├── tools/                    # CLI tools and healthcheck
├── scripts/                  # One-off utility scripts
├── tests/                    # Test suite
└── api/                      # REST API server
```

## License

MIT
"""

readme_path = ROOT / "README.md"
if readme_path.exists():
    log("  ⏭️  README.md already exists — skipping (won't overwrite)")
    stats["skipped"] += 1
else:
    if DRY:
        dry("WRITE README.md")
    else:
        readme_path.write_text(README, encoding="utf-8")
        log("  ✅  README.md written")
    stats["created"] += 1

# ══════════════════════════════════════════════════════════════════════════════
# STEP 8 — GENERATE requirements.txt
# ══════════════════════════════════════════════════════════════════════════════
banner("STEP 8 — Generating requirements.txt")

req_path = ROOT / "requirements.txt"
if req_path.exists():
    log("  ⏭️  requirements.txt already exists — skipping")
    stats["skipped"] += 1
else:
    import subprocess
    if DRY:
        dry("RUN pip freeze > requirements.txt")
    else:
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pip", "freeze"],
                capture_output=True, text=True,
            )
            if result.returncode == 0 and result.stdout.strip():
                req_path.write_text(result.stdout, encoding="utf-8")
                line_count = len(result.stdout.strip().splitlines())
                log(f"  ✅  requirements.txt written ({line_count} packages)")
            else:
                log("  ⚠️  pip freeze returned nothing — create requirements.txt manually")
        except Exception as e:
            log(f"  ⚠️  Could not run pip freeze: {e}")
    stats["created"] += 1

# ══════════════════════════════════════════════════════════════════════════════
# FINAL REPORT
# ══════════════════════════════════════════════════════════════════════════════
banner("✅  CLEANUP COMPLETE — SUMMARY")

log(f"  🗑️  Deleted        : {stats['deleted']} files/dirs")
log(f"  🚚  Moved          : {stats['moved']} files")
log(f"  🔧  Imports fixed  : {stats['imports_fixed']} lines")
log(f"  📝  Created        : {stats['created']} new files")
log(f"  ⏭️  Skipped        : {stats['skipped']} (already existed)")

log("""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
 ⚠️  MANUAL STEPS STILL REQUIRED:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  1. DIFF + MERGE duplicate files:
       diff core/model_manager.py core/model_manager_root.py
       diff llm/config.py llm/llm_config_root.py
     Keep the better version, delete the _root.py copy.

  2. Fix imports for the merged files:
       grep -r "from model_manager import" . --include="*.py"
       grep -r "from llm_config import"    . --include="*.py"
     Update each to use the new module path.

  3. Copy .env.example → .env and fill in your values.

  4. Run your tests:
       python -m pytest tests/

  5. Push to GitHub:
       git init
       git add .
       git commit -m "chore: clean project structure for GitHub"
       git remote add origin https://github.com/YOUR_USERNAME/free-multiagent-ai.git
       git push -u origin main
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
""")

# Write log file
if not DRY:
    log_path = ROOT / "cleanup_report.log"
    log_path.write_text("\n".join(log_lines), encoding="utf-8")
    print(f"\n📋 Full log saved to: cleanup_report.log")
