# engines/strategy_engine/nodes/scaffold_node.py
from __future__ import annotations

import os
import re
import subprocess
import sys
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional


_NODE_DIR     = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_NODE_DIR, "..", "..", ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(f"scaffold_node: {msg}")
    except Exception:
        pass


def _run_cmd(cmd: List[str], cwd: str, timeout: int = 120) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
        )
        return result.returncode == 0, result.stdout + result.stderr
    except FileNotFoundError:
        return False, f"Command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return False, f"Command timed out after {timeout}s: {' '.join(cmd)}"
    except Exception as e:
        return False, str(e)


def _scan_tree(root: str, max_files: int = 200) -> List[str]:
    files: List[str] = []
    for dirpath, _, filenames in os.walk(root):
        for fname in filenames:
            abs_path = os.path.join(dirpath, fname)
            rel_path = os.path.relpath(abs_path, root).replace("\\", "/")
            files.append(rel_path)
            if len(files) >= max_files:
                return files
    return files


def _safe_pkg_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9_]", "_", name.lower().strip())
    slug = re.sub(r"_+", "_", slug).strip("_")
    return slug or "my_project"


def _write_file(base: str, rel_path: str, content: str) -> None:
    abs_path = os.path.join(base, rel_path)
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    with open(abs_path, "w", encoding="utf-8") as f:
        f.write(content)


def _find_pip() -> str:
    for candidate in ["pip3", "pip"]:
        found = shutil.which(candidate)
        if found:
            return found
    return "pip"


# ──────────────────────────────────────────────────────────────
# KEYWORD HELPERS
# ──────────────────────────────────────────────────────────────

def _needs_l10n(req: str) -> bool:
    return any(k in req for k in (
        "l10n", "localiz", "language", "i18n", "arb", "intl",
        " vi ", "en+vi", "vietnamese", "multilingual",
    ))


def _needs_hive(req: str) -> bool:
    return any(k in req for k in (
        "hive", "persist", "storage", "offline", "database",
        "local db", "local storage", "cache", "isar",
    ))


# ──────────────────────────────────────────────────────────────
# PER-STACK BOOTSTRAP RECIPES
# ──────────────────────────────────────────────────────────────

def _strip_default_l10n(project_path: str, req: str) -> None:
    """
    Remove flutter_localizations / intl / l10n.yaml injected by `flutter create`
    unless the request explicitly asks for localisation.
    """
    import re as _re
    needs = any(k in req for k in (
        "l10n", "localiz", "language", "i18n", "arb", "intl",
        " vi ", "en+vi", "vietnamese", "multilingual",
    ))
    if needs:
        return  # keep everything

    # 1. Delete l10n.yaml if present
    l10n_yaml = os.path.join(project_path, "l10n.yaml")
    if os.path.exists(l10n_yaml):
        os.remove(l10n_yaml)

    # 2. Strip flutter_localizations and intl from pubspec.yaml
    pubspec = os.path.join(project_path, "pubspec.yaml")
    if not os.path.exists(pubspec):
        return
    with open(pubspec, encoding="utf-8") as f:
        lines = f.readlines()
    cleaned = [
        l for l in lines
        if not _re.search(r"flutter_localizations|intl:", l)
    ]
    if len(cleaned) != len(lines):
        with open(pubspec, "w", encoding="utf-8") as f:
            f.writelines(cleaned)

    # 3. Remove lib/l10n directory if empty/default
    l10n_dir = os.path.join(project_path, "lib", "l10n")
    if os.path.isdir(l10n_dir):
        import shutil as _shutil
        _shutil.rmtree(l10n_dir, ignore_errors=True)



def _scaffold_flutter(project_path: str, pkg_name: str, state: Dict) -> Dict:
    parent = str(Path(project_path).parent)
    os.makedirs(parent, exist_ok=True)
    commands_run: List[str] = []
    notes:        List[str] = []

    ok, out = _run_cmd(
        ["flutter", "create", "--org", "com.example",
         "--project-name", pkg_name, pkg_name],
        cwd=parent,
    )
    commands_run.append(f"flutter create {pkg_name}")
    if not ok:
        notes.append(f"flutter create failed: {out[:300]}")
        return {"ok": False, "commands_run": commands_run, "notes": notes}

    created = os.path.join(parent, pkg_name)
    if os.path.abspath(created) != os.path.abspath(project_path):
        if os.path.exists(project_path):
            shutil.rmtree(project_path)
        shutil.move(created, project_path)

    # Strip flutter_localizations and intl injected by `flutter create`
    # for non-l10n apps — prevents the entire gen-l10n/ARB loop
    _strip_default_l10n(project_path, (state.get("request") or "").lower())

    req = (state.get("request") or "").lower()
    packages: List[str] = []
    dev_pkgs: List[str] = ["flutter_lints"]

    if any(k in req for k in ("riverpod",)):
        packages.append("flutter_riverpod")
    elif any(k in req for k in ("bloc", "cubit")):
        packages += ["flutter_bloc", "bloc"]
    elif any(k in req for k in ("getx",)):
        packages.append("get")
    else:
        packages.append("provider")

    if any(k in req for k in ("route", "navigation", "router", "screen", "page", "nav")):
        packages.append("go_router")

    if _needs_hive(req):
        packages += ["hive", "hive_flutter"]
        dev_pkgs += ["hive_generator", "build_runner"]

    if any(k in req for k in ("http", "api", "rest", "network", "fetch", "dio")):
        packages.append("http")
    if any(k in req for k in ("firebase", "firestore", "auth")):
        packages += ["firebase_core", "firebase_auth", "cloud_firestore"]

    if _needs_l10n(req):
        packages.append("intl")

    if packages:
        ok_add, out_add = _run_cmd(
            ["flutter", "pub", "add"] + packages,
            cwd=project_path, timeout=120,
        )
        commands_run.append(f"flutter pub add {' '.join(packages)}")
        if not ok_add:
            notes.append(f"pub add failed (non-fatal): {out_add[:200]}")

    if dev_pkgs:
        ok_dev, out_dev = _run_cmd(
            ["flutter", "pub", "add", "--dev"] + dev_pkgs,
            cwd=project_path, timeout=120,
        )
        commands_run.append(f"flutter pub add --dev {' '.join(dev_pkgs)}")
        if not ok_dev:
            notes.append(f"pub add --dev failed (non-fatal): {out_dev[:200]}")

        # Optional l10n scaffold — only when explicitly requested
    if _needs_l10n(req):
        l10n_yaml_path = os.path.join(project_path, "l10n.yaml")
        arb_dir        = os.path.join(project_path, "lib", "l10n")
        arb_path       = os.path.join(arb_dir, "app_en.arb")
        os.makedirs(arb_dir, exist_ok=True)

        if not os.path.exists(l10n_yaml_path):
            _write_file(
                project_path,
                "l10n.yaml",
                "arb-dir: lib/l10n\n"
                "template-arb-file: app_en.arb\n"
                "output-localization-file: app_localizations.dart\n",
            )
        if not os.path.exists(arb_path):
            _write_file(
                arb_path,
                '{\n'
                '  "@@locale": "en",\n'
                f'  "appTitle": "{pkg_name}",\n'
                '  "@appTitle": {\n'
                '    "description": "The application title"\n'
                '  }\n'
                '}\n',
            )
        commands_run.append("wrote l10n.yaml + lib/l10n/app_en.arb")

    return {"ok": True, "commands_run": commands_run, "notes": notes}


def _scaffold_react(project_path: str, pkg_name: str, state: Dict) -> Dict:
    parent = str(Path(project_path).parent)
    os.makedirs(parent, exist_ok=True)
    commands_run, notes = [], []

    ok, out = _run_cmd(
        ["npm", "create", "vite@latest", pkg_name, "--", "--template", "react-ts"],
        cwd=parent, timeout=120,
    )
    commands_run.append(f"npm create vite@latest {pkg_name} -- --template react-ts")
    if not ok:
        notes.append(f"vite create failed: {out[:300]}")
        return {"ok": False, "commands_run": commands_run, "notes": notes}

    created = os.path.join(parent, pkg_name)
    if os.path.abspath(created) != os.path.abspath(project_path):
        if os.path.exists(project_path):
            shutil.rmtree(project_path)
        shutil.move(created, project_path)

    ok2, out2 = _run_cmd(["npm", "install"], cwd=project_path, timeout=120)
    commands_run.append("npm install")
    if not ok2:
        notes.append(f"npm install failed (non-fatal): {out2[:200]}")

    return {"ok": True, "commands_run": commands_run, "notes": notes}


def _scaffold_nextjs(project_path: str, pkg_name: str, state: Dict) -> Dict:
    parent = str(Path(project_path).parent)
    os.makedirs(parent, exist_ok=True)
    commands_run, notes = [], []

    ok, out = _run_cmd(
        ["npx", "create-next-app@latest", pkg_name,
         "--typescript", "--eslint", "--tailwind",
         "--src-dir", "--app", "--no-git"],
        cwd=parent, timeout=180,
    )
    commands_run.append(f"npx create-next-app@latest {pkg_name}")
    if not ok:
        notes.append(f"create-next-app failed: {out[:300]}")
        return {"ok": False, "commands_run": commands_run, "notes": notes}

    created = os.path.join(parent, pkg_name)
    if os.path.abspath(created) != os.path.abspath(project_path):
        if os.path.exists(project_path):
            shutil.rmtree(project_path)
        shutil.move(created, project_path)

    return {"ok": True, "commands_run": commands_run, "notes": notes}


def _scaffold_fastapi(project_path: str, pkg_name: str, state: Dict) -> Dict:
    os.makedirs(project_path, exist_ok=True)
    commands_run, notes = [], []

    ok, out = _run_cmd([sys.executable, "-m", "venv", "venv"], cwd=project_path)
    commands_run.append("python -m venv venv")

    pip = os.path.join(project_path, "venv", "bin", "pip")
    if not os.path.exists(pip):
        pip = os.path.join(project_path, "venv", "Scripts", "pip.exe")
    ok2, out2 = _run_cmd(
        [pip, "install", "fastapi", "uvicorn[standard]", "pydantic", "python-dotenv"],
        cwd=project_path, timeout=120,
    )
    commands_run.append("pip install fastapi uvicorn pydantic python-dotenv")
    if not ok2:
        notes.append(f"pip install failed: {out2[:200]}")

    _write_file(project_path, "requirements.txt",
        "fastapi\nuvicorn[standard]\npydantic\npython-dotenv\n")
    _write_file(project_path, "main.py",
        "from fastapi import FastAPI\n\napp = FastAPI()\n\n"
        "@app.get('/')\ndef root():\n    return {'message': 'Hello World'}\n"
    )
    for folder in ["app/routers", "app/models", "app/schemas", "app/services", "tests"]:
        os.makedirs(os.path.join(project_path, folder), exist_ok=True)
        _write_file(project_path, f"{folder}/__init__.py", "")

    commands_run.append("created fastapi folder structure + main.py")
    return {"ok": True, "commands_run": commands_run, "notes": notes}


def _scaffold_django(project_path: str, pkg_name: str, state: Dict) -> Dict:
    os.makedirs(project_path, exist_ok=True)
    commands_run, notes = [], []

    pip = _find_pip()
    _run_cmd([pip, "install", "django", "djangorestframework", "python-dotenv"],
             cwd=project_path, timeout=120)
    commands_run.append("pip install django djangorestframework")

    django_admin = shutil.which("django-admin") or "django-admin"
    ok2, out2 = _run_cmd([django_admin, "startproject", pkg_name, "."], cwd=project_path)
    commands_run.append(f"django-admin startproject {pkg_name}")
    if not ok2:
        notes.append(f"django startproject failed: {out2[:200]}")
        return {"ok": False, "commands_run": commands_run, "notes": notes}

    _write_file(project_path, "requirements.txt",
        "django\ndjangorestframework\npython-dotenv\n")
    return {"ok": True, "commands_run": commands_run, "notes": notes}


def _scaffold_node(project_path: str, pkg_name: str, state: Dict) -> Dict:
    os.makedirs(project_path, exist_ok=True)
    commands_run, notes = [], []

    _run_cmd(["npm", "init", "-y"], cwd=project_path)
    commands_run.append("npm init -y")

    ok2, out2 = _run_cmd(["npm", "install", "express", "dotenv"], cwd=project_path)
    commands_run.append("npm install express dotenv")
    if not ok2:
        notes.append(f"npm install failed: {out2[:200]}")

    _write_file(project_path, "index.js",
        "const express = require('express');\n"
        "const app = express();\n\n"
        "app.get('/', (req, res) => res.json({ message: 'Hello World' }));\n\n"
        "const PORT = process.env.PORT || 3000;\n"
        "app.listen(PORT, () => console.log(`Server running on port ${PORT}`));\n"
    )
    for folder in ["routes", "controllers", "models", "middleware"]:
        os.makedirs(os.path.join(project_path, folder), exist_ok=True)

    commands_run.append("created express folder structure + index.js")
    return {"ok": True, "commands_run": commands_run, "notes": notes}


def _scaffold_laravel(project_path: str, pkg_name: str, state: Dict) -> Dict:
    parent = str(Path(project_path).parent)
    os.makedirs(parent, exist_ok=True)
    commands_run, notes = [], []

    ok, out = _run_cmd(
        ["composer", "create-project", "laravel/laravel", pkg_name],
        cwd=parent, timeout=180,
    )
    commands_run.append(f"composer create-project laravel/laravel {pkg_name}")
    if not ok:
        notes.append(f"composer create-project failed: {out[:300]}")
        return {"ok": False, "commands_run": commands_run, "notes": notes}

    created = os.path.join(parent, pkg_name)
    if os.path.abspath(created) != os.path.abspath(project_path):
        if os.path.exists(project_path):
            shutil.rmtree(project_path)
        shutil.move(created, project_path)

    return {"ok": True, "commands_run": commands_run, "notes": notes}


def _scaffold_devops(project_path: str, pkg_name: str, state: Dict) -> Dict:
    os.makedirs(project_path, exist_ok=True)
    commands_run, notes = [], []

    for folder in ["terraform", "docker", "k8s", "scripts", "ci"]:
        os.makedirs(os.path.join(project_path, folder), exist_ok=True)

    _write_file(project_path, "terraform/main.tf",
        'terraform {\n  required_version = ">= 1.0"\n}\n\n'
        'provider "aws" {\n  region = "ap-southeast-1"\n}\n'
    )
    _write_file(project_path, "docker/Dockerfile",
        "FROM python:3.11-slim\nWORKDIR /app\nCOPY . .\nCMD [\"python\", \"main.py\"]\n"
    )
    _write_file(project_path, ".github/workflows/ci.yml",
        "name: CI\non: [push]\njobs:\n  build:\n    runs-on: ubuntu-latest\n"
        "    steps:\n      - uses: actions/checkout@v4\n"
    )
    commands_run.append("created terraform/, docker/, k8s/, ci/ scaffolds")
    return {"ok": True, "commands_run": commands_run, "notes": notes}


def _scaffold_ml(project_path: str, pkg_name: str, state: Dict) -> Dict:
    os.makedirs(project_path, exist_ok=True)
    commands_run, notes = [], []

    _run_cmd([sys.executable, "-m", "venv", "venv"], cwd=project_path)
    commands_run.append("python -m venv venv")

    pip = os.path.join(project_path, "venv", "bin", "pip")
    if not os.path.exists(pip):
        pip = os.path.join(project_path, "venv", "Scripts", "pip.exe")
    ok2, out2 = _run_cmd(
        [pip, "install", "torch", "numpy", "pandas", "scikit-learn", "mlflow", "jupyter"],
        cwd=project_path, timeout=180,
    )
    commands_run.append("pip install torch numpy pandas scikit-learn mlflow jupyter")
    if not ok2:
        notes.append(f"pip install failed (non-fatal): {out2[:200]}")

    for folder in ["data/raw", "data/processed", "notebooks",
                   "src/models", "src/utils", "experiments", "tests"]:
        os.makedirs(os.path.join(project_path, folder), exist_ok=True)

    _write_file(project_path, "requirements.txt",
        "torch\nnumpy\npandas\nscikit-learn\nmlflow\njupyter\n")
    _write_file(project_path, "README.md", f"# {pkg_name}\n\nML project scaffold.\n")
    commands_run.append("created ml folder structure + requirements.txt")
    return {"ok": True, "commands_run": commands_run, "notes": notes}


# ──────────────────────────────────────────────────────────────
# NON-TECH DEPT SCAFFOLDS
# ──────────────────────────────────────────────────────────────

_NON_TECH_STRUCTURES: Dict[str, List[str]] = {
    "marketing":  ["briefs", "campaigns", "assets", "analytics", "social"],
    "finance":    ["reports", "budgets", "forecasts", "invoices", "audits"],
    "hr":         ["policies", "hiring", "onboarding", "performance", "offboarding"],
    "sales":      ["proposals", "decks", "crm", "contracts", "pipeline"],
    "content":    ["drafts", "published", "assets", "briefs", "calendars"],
    "support":    ["tickets", "faqs", "runbooks", "escalations", "knowledge_base"],
    "accounting": ["ledgers", "payroll", "tax", "invoices", "reconciliation"],
    "security":   ["policies", "audits", "incidents", "compliance", "runbooks"],
    "legal":      ["contracts", "compliance", "ip", "policies", "filings"],
}
_NON_TECH_DEPTS = set(_NON_TECH_STRUCTURES.keys())


def _scaffold_nondept(project_path: str, pkg_name: str, dept: str, state: Dict) -> Dict:
    os.makedirs(project_path, exist_ok=True)
    commands_run, notes = [], []

    folders = _NON_TECH_STRUCTURES.get(
        dept, ["workspace", "documents", "assets", "reports", "archive"],
    )
    for folder in folders:
        fpath = os.path.join(project_path, folder)
        os.makedirs(fpath, exist_ok=True)
        _write_file(fpath, ".gitkeep", "")

    _write_file(project_path, "README.md",
        f"# {pkg_name}\n\nDept: {dept.upper()}\n\nFolders: {', '.join(folders)}\n")
    commands_run.append(f"created {dept} folder structure: {folders}")
    return {"ok": True, "commands_run": commands_run, "notes": notes}


# ──────────────────────────────────────────────────────────────
# STACK DETECTION
# ──────────────────────────────────────────────────────────────

_TECH_STACK_MAP = {
    "flutter":    _scaffold_flutter,
    "dart":       _scaffold_flutter,
    "react":      _scaffold_react,
    "vue":        _scaffold_react,
    "next":       _scaffold_nextjs,
    "nextjs":     _scaffold_nextjs,
    "fastapi":    _scaffold_fastapi,
    "python":     _scaffold_fastapi,
    "django":     _scaffold_django,
    "node":       _scaffold_node,
    "express":    _scaffold_node,
    "javascript": _scaffold_node,
    "laravel":    _scaffold_laravel,
    "php":        _scaffold_laravel,
    "devops":     _scaffold_devops,
    "terraform":  _scaffold_devops,
    "docker":     _scaffold_devops,
    "ml":         _scaffold_ml,
    "ai":         _scaffold_ml,
    "data":       _scaffold_ml,
}


def _detect_stack(state: Dict[str, Any]) -> str:
    for key in ("framework", "domain", "project_type", "dept"):
        val = (state.get(key) or "").lower().strip()
        if val in _TECH_STACK_MAP:
            return val
        for stack_key in _TECH_STACK_MAP:
            if stack_key in val:
                return stack_key
    req = (state.get("request") or "").lower()
    for stack_key in _TECH_STACK_MAP:
        if stack_key in req:
            return stack_key
    return "generic"


def _detect_dept(state: Dict[str, Any]) -> str:
    for key in ("dept", "domain", "project_type"):
        val = (state.get(key) or "").lower().strip()
        if val in _NON_TECH_DEPTS:
            return val
    return ""


# ──────────────────────────────────────────────────────────────
# MAIN NODE
# ──────────────────────────────────────────────────────────────

def scaffold_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Universal project scaffold node.

    BUG FIX — output_dir collision:
    Previously, scaffold_node set state["output_dir"] = project_path correctly,
    but run_task_pipeline() called safe_output_dir(task.subtask) AFTER this node,
    generating a NEW slug-based directory and overwriting output_dir in the
    make_initial_state() call. The scaffold folder was then orphaned and the
    coder wrote into a completely different directory.

    FIX: This node now writes output_dir AND scaffolded_dir into state.
    run_task_pipeline() must check state["scaffolded_dir"] BEFORE calling
    safe_output_dir() — if scaffolded_dir exists and is a real directory,
    reuse it as output_dir instead of generating a new slug path.

    Downstream pipeline contract:
      state["output_dir"]     = canonical project path (coder must write here)
      state["project_path"]   = same as output_dir
      state["scaffolded_dir"] = same — sentinel for run_task_pipeline to detect
      state["package_name"]   = safe slug used for flutter create / pubspec
      state["existing_files"] = list of files already in the scaffold
      state["project_mode"]   = "new"
    """
    # ── resolve project_path ──────────────────────────────────
    # Priority: state["output_dir"] > state["project_path"] > fallback
    # This means if run_task_pipeline set output_dir before calling scaffold,
    # we respect it. Otherwise we derive from package_name.
    project_path = (
        state.get("output_dir")
        or state.get("project_path")
        or ""
    )
    pkg_name = _safe_pkg_name(
        state.get("package_name")
        or state.get("project_name")
        or "my_project"
    )
    if not project_path:
        try:
            from core.config import OUTPUT_BASE_DIR
            base = OUTPUT_BASE_DIR
        except ImportError:
            base = os.path.join(_PROJECT_ROOT, "output")
        project_path = os.path.join(base, pkg_name)

    _log(f"START pkg={pkg_name} project_path={project_path}")

    stack = _detect_stack(state)
    dept  = _detect_dept(state)

    # ── run scaffold ──────────────────────────────────────────
    if stack in _TECH_STACK_MAP:
        print(f"  🧱 scaffold_node | stack={stack} | pkg={pkg_name}")
        result = _TECH_STACK_MAP[stack](project_path, pkg_name, state)
    elif dept in _NON_TECH_DEPTS:
        print(f"  📁 scaffold_node | dept={dept} | pkg={pkg_name}")
        result = _scaffold_nondept(project_path, pkg_name, dept, state)
    else:
        print(f"  📁 scaffold_node | generic folder scaffold | pkg={pkg_name}")
        os.makedirs(project_path, exist_ok=True)
        result = {
            "ok": True,
            "commands_run": ["created project folder"],
            "notes": ["No specific stack detected — generic scaffold"],
        }

    # ── scan tree ─────────────────────────────────────────────
    existing_files = _scan_tree(project_path) if os.path.isdir(project_path) else []

    manifest = {
        "template_key":  stack or dept or "generic",
        "package_name":  pkg_name,
        "commands_run":  result.get("commands_run", []),
        "verified":      result.get("ok", False),
        "notes":         result.get("notes", []),
        "project_path":  project_path,
        "files_created": len(existing_files),
    }

    _log(
        f"END ok={result.get('ok')} files={len(existing_files)} "
        f"cmds={result.get('commands_run')}"
    )

    # ── BUG FIX: return a clean patch dict, not mutated state ─
    # Returning {**state, ...} ensures LangGraph merges these keys
    # correctly without dropping unrelated state keys.
    # scaffolded_dir is the sentinel that run_task_pipeline must
    # check to avoid generating a second output directory.
    return {
        **state,
        "scaffold_manifest": manifest,
        "project_mode":      "new",
        "project_path":      project_path,
        "output_dir":        project_path,   # ← coder reads this
        "scaffolded_dir":    project_path,   # ← sentinel for pipeline
        "package_name":      pkg_name,
        "existing_files":    existing_files,
    }
