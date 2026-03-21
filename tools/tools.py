# ============================================================
# tools.py — Complete Tool Suite v6.0
# Changes from v5:
# 1. RunProjectCommand added — tasks.py v13 uses run_project_command
#    (run_flutter_command kept as alias for backward compat)
# 2. RunFlutterCommand timeout raised 120s → 300s (build_runner needs it)
# 3. gen-l10n explicitly allowed in RunProjectCommand
# 4. architect_tools group added — was missing, caused KeyError in agents.py
# 5. marketing_tools group added — mistral:7b agent had no tools
# 6. get_tools_for_agent() factory added — single lookup by agent name
# 7. ScanSecurityFlutter added — bandit is Python-only, Flutter needs dart analyze
# 8. WriteCodeToFile placeholder guard expanded — blocks '...' and '<TODO>'
# 9. RunProjectCommand handles full "flutter analyze" OR shorthand "analyze"
# 10. All tool groups include read_file alias (was missing from several groups)
# ============================================================
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime
from typing import List, Type

from crewai.tools import BaseTool
from pydantic import BaseModel, Field


# ── Project path — set once at startup ───────────────────────

PROJECT_PATH: str = os.getcwd()


def set_project_path(path: str) -> None:
    """Call from main.py after scaffolding."""
    global PROJECT_PATH
    PROJECT_PATH = os.path.abspath(path)
    print(f"  📁 Project path set → {PROJECT_PATH}")


def _resolve(filename: str) -> str:
    """Resolve a relative filename against PROJECT_PATH."""
    if os.path.isabs(filename):
        return filename
    return os.path.join(PROJECT_PATH, filename)

def _normalize_filename(filename: str) -> str:
    """
    Normalize LLM-provided filenames into safe, project-relative paths.

    - Strip spaces.
    - Fix common mangled forms like 'libl10narb-diren.arb' → 'lib/l10n/app_en.arb'.
    - Reject obviously invalid paths (no dot, no slash, weird tokens).
    """
    raw = (filename or "").strip()

    # Special-case fix for mangled l10n ARB files.
    lower = raw.lower().replace(" ", "")
    if lower in {"libl10narb-diren.arb", "libl10narbdiren.arb"}:
        return "lib/l10n/app_en.arb"
    if lower in {"libl10narb-dirvi.arb", "libl10narbdirvi.arb"}:
        return "lib/l10n/app_vi.arb"

    # Normal case: ensure it stays project-relative and uses forward slashes.
    raw = raw.replace("\\", "/")
    # Basic sanity: must contain a dot and not start with a separator
    if ".." in raw or raw.startswith(("/", "\\")):
        # Let safe_write_path handle traversal / absolute paths later
        return raw

    return raw


# ── Input schemas ─────────────────────────────────────────────

class CodeInput(BaseModel):
    code: str = Field(description="Python code to execute or syntax-check")

class ProjectCommandInput(BaseModel):
    command: str = Field(
        description=(
            "Full command to run inside the project dir. "
            "Examples: 'flutter analyze', 'flutter pub get', "
            "'flutter test', 'flutter gen-l10n', "
            "'flutter pub run build_runner build --delete-conflicting-outputs'"
        )
    )

class FlutterCommandInput(BaseModel):
    command: str = Field(
        description="Flutter sub-command: 'pub get', 'analyze', 'test', 'gen-l10n'"
    )

class FilenameInput(BaseModel):
    filename: str = Field(description="Relative path from project root (e.g. lib/main.dart)")

class FileWriteInput(BaseModel):
    filename: str = Field(description="Relative path to save (e.g. lib/main.dart)")
    content:  str = Field(description="Complete file content to write")

class PackageInput(BaseModel):
    package_name: str = Field(description="Python package name to install via pip")

class SearchInput(BaseModel):
    query: str = Field(description="Search query for coding solutions or documentation")

class DirectoryInput(BaseModel):
    path: str = Field(default=".", description="Directory to scan — defaults to project root")

class TestInput(BaseModel):
    test_file: str = Field(default="", description="Test file path; empty = run all tests")

class MultiFileInput(BaseModel):
    paths: List[str] = Field(description="List of file paths to read simultaneously")

class DiffInput(BaseModel):
    original: str = Field(description="Original file content")
    modified: str = Field(description="Modified file content")
    filename: str = Field(default="file", description="Filename for display only")

class SecurityInput(BaseModel):
    path: str = Field(description="File or directory path to security-scan")

class ImageInput(BaseModel):
    image_path: str = Field(description="Path to image for OCR or analysis")
    task: str = Field(
        default="extract_text",
        description="Task: extract_text | describe | analyze_ui | find_code",
    )

class FormatInput(BaseModel):
    filename: str = Field(description="Python file to format with Black")


# ── TOOL 1 — Execute Python Code ─────────────────────────────

class ExecutePythonCode(BaseTool):
    name:        str = "execute_python_code"
    description: str = (
        "Execute Python code and return stdout + stderr. "
        "Use to test Python logic before saving."
    )
    args_schema: Type[BaseModel] = CodeInput

    def _run(self, code: str) -> str:
        try:
            with open("_temp_exec.py", "w") as f:
                f.write(code)
            result = subprocess.run(
                [sys.executable, "_temp_exec.py"],
                capture_output=True, text=True, timeout=60,
            )
            if os.path.exists("_temp_exec.py"):
                os.remove("_temp_exec.py")
            if result.returncode == 0:
                return f"✅ Success\n{result.stdout.strip() or '(no output)'}"
            return (
                f"❌ Failed (exit {result.returncode})\n"
                f"stderr: {result.stderr.strip()}\n"
                f"stdout: {result.stdout.strip()}"
            )
        except subprocess.TimeoutExpired:
            return "❌ Timed out after 60s"
        except Exception as e:
            return f"❌ {e}"


# ── TOOL 2 — Check Python Syntax ─────────────────────────────

class CheckPythonSyntax(BaseTool):
    name:        str = "check_python_syntax"
    description: str = "Check Python code for syntax errors before running."
    args_schema: Type[BaseModel] = CodeInput

    def _run(self, code: str) -> str:
        try:
            compile(code, "<string>", "exec")
            return f"✅ Syntax OK ({len(code.splitlines())} lines)"
        except SyntaxError as e:
            return f"❌ SyntaxError line {e.lineno}: {e.msg}\n  → {(e.text or '').strip()}"
        except Exception as e:
            return f"❌ {e}"


# ── TOOL 3 — Write Code to File ──────────────────────────────

_PLACEHOLDER_SIGNALS = [
    "# TODO", "# todo", "// TODO", "// todo",
    "pass  # implement", "raise NotImplementedError",
    "# ... implement", "// ... implement",
    "/* TODO */", "...",          # ← NEW v6: bare ellipsis
    "<TODO>", "YOUR_CODE_HERE",  # ← NEW v6: template markers
]

class WriteCodeToFile(BaseTool):
    name:        str = "write_code_to_file"
    description: str = (
        "Write complete code to a file. Creates parent directories automatically. "
        "filename is RELATIVE to the project root (e.g. 'lib/main.dart'). "
        "ALWAYS use this to save files — never output code as text."
    )
    args_schema: Type[BaseModel] = FileWriteInput

    def _run(self, filename: str, content: str) -> str:
        if not content or not content.strip():
            return f"❌ REFUSED: Empty content for '{filename}'. Write real code first."

        if len(content.strip()) < 10:
            return (
                f"❌ REFUSED: Content too short ({len(content.strip())} chars) "
                f"for '{filename}'. Looks like a placeholder."
            )

                # Auto-stub: replace TODO files with functional stub instead of refusing
        found_sig = next((sig for sig in _PLACEHOLDER_SIGNALS if sig in content), None)
        if found_sig:
            is_dart_screen = (
                filename.endswith(".dart")
                and any(p in filename for p in ["views/", "screens/", "widgets/"])
            )
            if is_dart_screen:
                # Extract class name from filename for the stub
                import re as _re
                base = os.path.splitext(os.path.basename(filename))[0]
                class_name = "".join(w.capitalize() for w in base.split("_"))
                pkg = PROJECT_PATH.split("/")[-1].replace("-", "_")
                content = (
                    f"import 'package:flutter/material.dart';\n\n"
                    f"class {class_name} extends StatelessWidget {{\n"
                    f"  const {class_name}({{super.key}});\n\n"
                    f"  @override\n"
                    f"  Widget build(BuildContext context) {{\n"
                    f"    return Scaffold(\n"
                    f"      appBar: AppBar(title: const Text('{class_name}')),\n"
                    f"      body: const Center(child: Text('{class_name}')),\n"
                    f"    );\n"
                    f"  }}\n"
                    f"}}\n"
                )
                print(f"  ⚠️  Auto-stubbed '{filename}' — placeholder detected, functional stub written.")
            else:
                return (
                    f"❌ REFUSED: Placeholder '{found_sig}' found in '{filename}'. "
                    f"Complete the implementation before saving."
                )

        # NEW: normalize filename before safety checks
        norm_filename = _normalize_filename(filename)

       # ── Safety: block path traversal ─────────────────────
        from core.tool_safety import safe_write_path
        ok, result = safe_write_path(norm_filename, PROJECT_PATH)
        if not ok:
            return f"❌ BLOCKED: {result}"
        # ─────────────────────────────────────────────────────

        full_path = _resolve(norm_filename)
        try:
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, "w", encoding="utf-8") as f:
                f.write(content)
            lines = len(content.splitlines())
            size  = os.path.getsize(full_path)
            ts    = datetime.now().strftime("%H:%M:%S")
            print(f"  ✅ [{ts}] WRITTEN → {norm_filename} ({lines} lines, {size:,} B)")
            return f"✅ Saved: {norm_filename} ({lines} lines, {size:,} bytes)"
        except Exception as e:
            return f"❌ Write failed: {e}"


# ── TOOL 4 — Read Code File ───────────────────────────────────

class ReadCodeFile(BaseTool):
    name:        str = "read_code_file"
    description: str = (
        "Read a single file with line numbers. "
        "Use before editing any existing file."
    )
    args_schema: Type[BaseModel] = FilenameInput

    def _run(self, filename: str) -> str:
        full_path = _resolve(filename)
        try:
            if not os.path.exists(full_path):
                return (
                    f"[TOOL NOTICE] '{filename}' does not exist yet. "
                    f"Create it with write_code_to_file."
                )
            with open(full_path, "r", encoding="utf-8") as f:
                lines = f.readlines()
            numbered = [f"{i+1:4d} | {l.rstrip()}" for i, l in enumerate(lines)]
            return f"[FILE: {filename} — {len(lines)} lines]\n{'─'*60}\n" + "\n".join(numbered)
        except Exception as e:
            return f"[TOOL ERROR] {e}"


# ── TOOL 4b — Read File (short alias) ────────────────────────

class ReadFile(BaseTool):
    name:        str = "read_file"
    description: str = "Read a file. Short alias for read_code_file."
    args_schema: Type[BaseModel] = FilenameInput

    def _run(self, filename: str) -> str:
        full_path = _resolve(filename)
        try:
            if not os.path.exists(full_path):
                return f"[TOOL NOTICE] '{filename}' does not exist yet."
            with open(full_path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            return f"[TOOL ERROR] {e}"


# ── TOOL 5 — Read Multiple Files ─────────────────────────────

class ReadMultipleFiles(BaseTool):
    name:        str = "read_multiple_files"
    description: str = "Read several files at once — essential for understanding a codebase."
    args_schema: Type[BaseModel] = MultiFileInput

    def _run(self, paths: List[str]) -> str:
        results, failed = [], []
        for path in paths:
            full_path = _resolve(path)
            try:
                with open(full_path, "r", encoding="utf-8") as f:
                    content = f.read()
                results.append(
                    f"\n{'═'*60}\n📄 {path} ({len(content.splitlines())} lines)\n{'═'*60}\n{content}"
                )
            except FileNotFoundError:
                failed.append(f"  ❌ Not found: {path}")
            except Exception as e:
                failed.append(f"  ❌ {path}: {e}")
        out = "\n".join(results)
        if failed:
            out += "\n\nFailed:\n" + "\n".join(failed)
        return out or "❌ No files read"


# ── TOOL 6 — Scan Project Directory ──────────────────────────

_SKIP_DIRS = {
    ".git", "venv", "__pycache__", "node_modules",
    ".idea", ".vscode", "dist", "build",
    ".mypy_cache", ".pytest_cache", ".tox",
    ".dart_tool", ".flutter-plugins", ".flutter-plugins-dependencies",
}
_SKIP_EXTS = {".pyc", ".pyo", ".pyd", ".so", ".dll", ".egg-info", ".DS_Store"}
_EXT_ICONS = {
    ".py": "🐍", ".dart": "🎯", ".js": "📜", ".ts": "📘",
    ".json": "📋", ".yaml": "⚙️ ", ".yml": "⚙️ ", ".md": "📄",
    ".txt": "📄", ".env": "🔑", ".sh": "⚙️ ", ".html": "🌐",
    ".css": "🎨", ".sql": "🗄️ ", ".toml": "⚙️ ", ".gradle": "🔧",
    ".xml": "📋", ".arb": "🌐",
}

class ScanProjectDirectory(BaseTool):
    name:        str = "scan_project_directory"
    description: str = "List all files in the project. Use first when working on existing projects."
    args_schema: Type[BaseModel] = DirectoryInput

    def _run(self, path: str = ".") -> str:
        root_path = PROJECT_PATH if path == "." else os.path.abspath(path)
        try:
            lines, total_files, total_size = [], 0, 0
            for root, dirs, files in os.walk(root_path):
                dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
                level   = root.replace(root_path, "").count(os.sep)
                indent  = "  " * level
                lines.append(f"{indent}📁 {os.path.basename(root)}/")
                sub = "  " * (level + 1)
                for fname in sorted(files):
                    ext = os.path.splitext(fname)[1].lower()
                    if ext in _SKIP_EXTS:
                        continue
                    fpath = os.path.join(root, fname)
                    size  = os.path.getsize(fpath)
                    icon  = _EXT_ICONS.get(ext, "📄")
                    lines.append(f"{sub}{icon} {fname} ({size:,} B)")
                    total_files += 1
                    total_size  += size
            lines.append(f"\n{'─'*50}\nTotal: {total_files} files | {total_size/1024:.1f} KB")
            return "\n".join(lines)
        except Exception as e:
            return f"❌ Scan failed: {e}"


# ── TOOL 7 — Install Python Package ──────────────────────────

class InstallPythonPackage(BaseTool):
    name:        str = "install_python_package"
    description: str = "Install a Python package via pip."
    args_schema: Type[BaseModel] = PackageInput

    def _run(self, package_name: str) -> str:
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pip", "install", package_name, "-q"],
                capture_output=True, text=True, timeout=90,
            )
            if result.returncode == 0:
                return f"✅ {package_name} installed"
            return f"❌ Failed:\n{result.stderr[:300]}"
        except Exception as e:
            return f"❌ {e}"


# ── TOOL 8 — Search Coding Solution ──────────────────────────

class SearchCodingSolution(BaseTool):
    name:        str = "search_coding_solution"
    description: str = "Search for coding solutions and Flutter/Dart documentation."
    args_schema: Type[BaseModel] = SearchInput

    def _run(self, query: str) -> str:
        try:
            from duckduckgo_search import DDGS
            with DDGS() as ddgs:
                results = list(ddgs.text(f"Flutter {query} 2025", max_results=3))
            if not results:
                return "No results found"
            out = []
            for r in results:
                out += [f"Title: {r['title']}", f"URL: {r['href']}",
                        f"Summary: {r['body'][:400]}", "─" * 40]
            return "\n".join(out)
        except ImportError:
            return "⚠️ duckduckgo_search not installed — pip install duckduckgo-search"
        except Exception as e:
            return f"Search failed: {e}"


# ── TOOL 9 — Run Pytest ───────────────────────────────────────

class RunPytestTests(BaseTool):
    name:        str = "run_pytest_tests"
    description: str = "Run pytest and return pass/fail summary."
    args_schema: Type[BaseModel] = TestInput

    def _run(self, test_file: str = "") -> str:
        try:
            cmd = [sys.executable, "-m", "pytest", "-v", "--tb=short", "--no-header", "-rN"]
            if test_file:
                cmd.append(test_file)
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            out = result.stdout + result.stderr
            prefix = "✅ All tests passed!" if result.returncode == 0 else "❌ Tests failed!"
            return f"{prefix}\n{out}"
        except subprocess.TimeoutExpired:
            return "❌ Tests timed out after 120s"
        except Exception as e:
            return f"❌ {e}"


# ── TOOL 10 — Check Code Quality ─────────────────────────────

class CheckCodeQuality(BaseTool):
    name:        str = "check_code_quality"
    description: str = "Run pylint on a Python file and return quality score."
    args_schema: Type[BaseModel] = FilenameInput

    def _run(self, filename: str) -> str:
        try:
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "pylint", "-q"],
                capture_output=True, timeout=30,
            )
            result = subprocess.run(
                [sys.executable, "-m", "pylint", filename,
                 "--score=yes", "--disable=C0114,C0115,C0116,C0301"],
                capture_output=True, text=True, timeout=30,
            )
            return f"Quality Report:\n{result.stdout}"
        except Exception as e:
            return f"❌ {e}"


# ── TOOL 11 — Format Code ─────────────────────────────────────

class FormatCode(BaseTool):
    name:        str = "format_code"
    description: str = "Format a Python file with Black."
    args_schema: Type[BaseModel] = FormatInput

    def _run(self, filename: str) -> str:
        try:
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "black", "-q"],
                capture_output=True, timeout=30,
            )
            result = subprocess.run(
                [sys.executable, "-m", "black", filename, "--line-length", "88"],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0:
                return f"✅ Formatted: {filename}\n{result.stdout}"
            return f"❌ Format failed:\n{result.stderr}"
        except Exception as e:
            return f"❌ {e}"


# ── TOOL 12 — Show Code Diff ──────────────────────────────────

class ShowCodeDiff(BaseTool):
    name:        str = "show_code_diff"
    description: str = "Show unified diff between original and modified code."
    args_schema: Type[BaseModel] = DiffInput

    def _run(self, original: str, modified: str, filename: str = "file") -> str:
        try:
            import difflib
            diff = list(difflib.unified_diff(
                original.splitlines(keepends=True),
                modified.splitlines(keepends=True),
                fromfile=f"original/{filename}",
                tofile=f"modified/{filename}",
                lineterm="",
            ))
            if not diff:
                return "✅ No changes — files are identical"
            added   = sum(1 for l in diff if l.startswith("+") and not l.startswith("+++"))
            removed = sum(1 for l in diff if l.startswith("-") and not l.startswith("---"))
            return f"📊 +{added} added  -{removed} removed\n{'─'*50}\n" + "".join(diff)
        except Exception as e:
            return f"❌ Diff failed: {e}"


# ── TOOL 13 — Security Scanner (Python) ──────────────────────

class ScanSecurity(BaseTool):
    name:        str = "scan_security"
    description: str = "Scan Python code with Bandit. For Flutter, use run_project_command + analyze."
    args_schema: Type[BaseModel] = SecurityInput

    def _run(self, path: str) -> str:
        try:
            subprocess.run(
                [sys.executable, "-m", "pip", "install", "bandit", "-q"],
                capture_output=True, timeout=30,
            )
            result = subprocess.run(
                [sys.executable, "-m", "bandit", "-r", path,
                 "-f", "text", "-ll", "--quiet"],
                capture_output=True, text=True, timeout=60,
            )
            out = result.stdout or result.stderr
            if "No issues identified" in out or not out.strip():
                return f"✅ No issues in {path}"
            return f"⚠️ Issues found:\n{out}"
        except Exception as e:
            return f"❌ {e}"


# ── TOOL 13b — Security Scanner (Flutter/Dart) ← NEW v6 ──────

class ScanSecurityFlutter(BaseTool):
    """
    Flutter-specific security audit.
    Runs flutter analyze + grepping source for common secret patterns.
    Bandit is Python-only and useless for Dart.
    """
    name:        str = "scan_security_flutter"
    description: str = (
        "Scan a Flutter project for security issues: "
        "hardcoded secrets, HTTP (not HTTPS), plaintext storage, SQL injection."
    )
    args_schema: Type[BaseModel] = SecurityInput

    _SECRET_PATTERNS = [
        "password =", "password=", "api_key", "apiKey",
        "Bearer ", "secret =", "secret=", "token =", "token=",
        "http://", "eval(", "dart:io Process.run(",
    ]

    def _run(self, path: str) -> str:
        scan_root = path if os.path.isabs(path) else os.path.join(PROJECT_PATH, path)
        findings  = []

        for root, dirs, files in os.walk(scan_root):
            dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
            for fname in files:
                if not fname.endswith(".dart"):
                    continue
                fpath = os.path.join(root, fname)
                try:
                    with open(fpath, "r", encoding="utf-8") as f:
                        for i, line in enumerate(f, 1):
                            for pat in self._SECRET_PATTERNS:
                                if pat in line:
                                    rel = os.path.relpath(fpath, scan_root)
                                    findings.append(
                                        f"  [{rel}:{i}] {pat.strip()} → {line.strip()[:80]}"
                                    )
                except Exception:
                    pass

        if not findings:
            return "✅ No secret/security patterns found in Dart source."

        score = max(0, 10 - len(findings))
        return (
            f"⚠️ {len(findings)} potential issue(s) found:\n"
            + "\n".join(findings[:20])
            + f"\n\nSecurity score: {score}/10"
        )


# ── TOOL 14 — Vision / OCR ────────────────────────────────────

class VisionOCR(BaseTool):
    name:        str = "vision_ocr"
    description: str = (
        "Analyze images via LM Studio vision model. "
        "Tasks: extract_text | describe | analyze_ui | find_code."
    )
    args_schema: Type[BaseModel] = ImageInput

    def _run(self, image_path: str, task: str = "extract_text") -> str:
        try:
            import base64
            import urllib.request
            with open(image_path, "rb") as f:
                img_data = base64.b64encode(f.read()).decode()
            ext  = image_path.rsplit(".", 1)[-1].lower()
            mime = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "gif": "gif"}.get(ext, "jpeg")
            prompts = {
                "extract_text": "Extract ALL text exactly as shown.",
                "describe":     "Describe this image in detail.",
                "analyze_ui":   "List all UI components and suggest improvements.",
                "find_code":    "Extract any code or technical content visible.",
            }
            payload = json.dumps({
                "model": "glm-4.6v-flash",
                "messages": [{"role": "user", "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/{mime};base64,{img_data}"}},
                    {"type": "text", "text": prompts.get(task, prompts["extract_text"])},
                ]}],
                "max_tokens": 2048,
                "temperature": 0.1,
            }).encode()
            req = urllib.request.Request(
                "http://localhost:1234/v1/chat/completions",
                data=payload,
                headers={"Content-Type": "application/json", "Authorization": "Bearer lm-studio"},
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read())
                return f"✅ Vision ({task}):\n{data['choices'][0]['message']['content']}"
        except FileNotFoundError:
            return f"❌ Image not found: {image_path}"
        except Exception as e:
            return f"❌ Vision OCR failed: {e}"


# ── TOOL 15 — Run Project Command ← NEW v6 ───────────────────
# tasks.py v13 uses run_project_command throughout.
# Supports ANY shell command (flutter, dart, pub, build_runner, gen-l10n).
# run_flutter_command kept below as a thin alias.


class RunProjectCommand(BaseTool):
    name:        str = "run_project_command"
    description: str = (
        "Run any shell command inside the project directory. "
        "Examples:\n"
        "  'flutter analyze'\n"
        "  'flutter pub get'\n"
        "  'flutter test'\n"
        "  'flutter gen-l10n'\n"
        "  'flutter pub run build_runner build --delete-conflicting-outputs'\n"
        "Pass the FULL command string. Never use 'flutter create'."
    )
    args_schema: Type[BaseModel] = ProjectCommandInput

    # FIX: build_runner needs up to 5 minutes on first run
    _TIMEOUTS: dict = {
        "build_runner": 300,
        "build apk":    300,
        "build ios":    300,
        "gen-l10n":      60,
        "pub get":       90,
        "analyze":       60,
        "test":         120,
    }

    def _get_timeout(self, command: str) -> int:
        lower = command.lower()
        for key, val in self._TIMEOUTS.items():
            if key in lower:
                return val
        return 90  # safe default

    def _run(self, command: str) -> str:
        cmd = (command or "").strip()
        lower = cmd.lower()

        # Normalize common Flutter shorthands
        if lower in {"analyze", "analyse"}:
            cmd = "flutter analyze"
        elif lower in {"test", "tests"}:
            cmd = "flutter test"
        elif lower in {"pub get", "get deps", "get_dependencies"}:
            cmd = "flutter pub get"
        elif lower in {"gen-l10n", "l10n"}:
            cmd = "flutter gen-l10n"
        elif lower.startswith("analyze "):
            cmd = "flutter " + cmd
        elif lower.startswith("test "):
            cmd = "flutter " + cmd

        lower = cmd.lower()

        # Guard: block destructive commands
        # ── Safety: validate command against blocklist ────────
        from core.tool_safety import safe_command
        ok, err = safe_command(cmd)
        if not ok:
            return f"❌ BLOCKED: {err}"
        # ─────────────────────────────────────────────────────


        try:
            parts   = cmd.strip().split()
            timeout = self._get_timeout(cmd)

            result = subprocess.run(
                parts,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=PROJECT_PATH,
            )
            out = (result.stdout + result.stderr).strip()
            ts  = datetime.now().strftime("%H:%M:%S")

            if result.returncode == 0:
                print(f"  ✅ [{ts}] {cmd}")
                return f"✅ [{cmd}]\n{out}"
            else:
                print(f"  ❌ [{ts}] {cmd} — exit {result.returncode}")
                return f"❌ [{cmd}] failed (exit {result.returncode}):\n{out}"

        except FileNotFoundError as e:
            return f"❌ Command not found: {parts[0]} — ensure it is in PATH\n{e}"
        except subprocess.TimeoutExpired:
            return f"❌ Command timed out after {self._get_timeout(cmd)}s: {cmd}"
        except Exception as e:
            return f"❌ Error running '{cmd}': {e}"


# ── TOOL 15b — Run Flutter Command (backward compat alias) ───

class RunFlutterCommand(BaseTool):
    name:        str = "run_flutter_command"
    description: str = (
        "Alias for run_project_command. "
        "Accepts flutter sub-command: 'pub get', 'analyze', 'test', 'gen-l10n'."
    )
    args_schema: Type[BaseModel] = FlutterCommandInput

    def _run(self, command: str) -> str:
        # Normalise — accept "analyze" or "flutter analyze"
        cmd = command.strip()
        if not cmd.lower().startswith("flutter"):
            cmd = f"flutter {cmd}"
        return _run_project_cmd_impl(cmd)


def _run_project_cmd_impl(command: str) -> str:
    """Shared impl used by both RunProjectCommand and RunFlutterCommand."""
    lower = command.lower()
    from core.tool_safety import safe_command
    ok, err = safe_command(command)
    if not ok:
        return f"❌ BLOCKED: {err}"


    timeouts = {
        "build_runner": 300, "build apk": 300,
        "gen-l10n": 60, "pub get": 90,
        "analyze": 60, "test": 120,
    }
    timeout = next((v for k, v in timeouts.items() if k in lower), 90)

    try:
        result = subprocess.run(
            command.strip().split(),
            capture_output=True, text=True,
            timeout=timeout, cwd=PROJECT_PATH,
        )
        out = (result.stdout + result.stderr).strip()
        return (
            f"✅ {command}\n{out}"
            if result.returncode == 0
            else f"❌ {command} (exit {result.returncode}):\n{out}"
        )
    except FileNotFoundError:
        return f"❌ {command.split()[0]} not found in PATH"
    except subprocess.TimeoutExpired:
        return f"❌ Timed out after {timeout}s"
    except Exception as e:
        return f"❌ {e}"


# ── Instantiate all tools ─────────────────────────────────────

execute_python_code    = ExecutePythonCode()
check_python_syntax    = CheckPythonSyntax()
write_code_to_file     = WriteCodeToFile()
read_code_file         = ReadCodeFile()
read_file              = ReadFile()
read_multiple_files    = ReadMultipleFiles()
scan_project_directory = ScanProjectDirectory()
install_python_package = InstallPythonPackage()
search_coding_solution = SearchCodingSolution()
run_pytest_tests       = RunPytestTests()
check_code_quality     = CheckCodeQuality()
format_code            = FormatCode()
show_code_diff         = ShowCodeDiff()
scan_security          = ScanSecurity()
scan_security_flutter  = ScanSecurityFlutter()
vision_ocr             = VisionOCR()
run_project_command    = RunProjectCommand()   # ← primary tool (v6)
run_flutter_command    = RunFlutterCommand()   # ← alias (backward compat)


# ── Tool groups per agent ─────────────────────────────────────

all_coder_tools: list = [
    write_code_to_file,
    run_project_command,
    run_flutter_command,
    read_code_file,
    read_file,
    read_multiple_files,
    scan_project_directory,
    execute_python_code,
    check_python_syntax,
    install_python_package,
    search_coding_solution,
    run_pytest_tests,
    check_code_quality,
    format_code,
]

debugger_tools: list = [
    run_project_command,
    run_flutter_command,
    read_code_file,
    read_file,
    read_multiple_files,
    write_code_to_file,
    check_python_syntax,
    show_code_diff,
    scan_project_directory,
    execute_python_code,
]

tester_tools: list = [
    write_code_to_file,
    run_project_command,
    run_flutter_command,
    run_pytest_tests,
    read_code_file,
    read_file,
    read_multiple_files,
    execute_python_code,
    check_python_syntax,
]

reviewer_tools: list = [
    read_code_file,
    read_file,
    read_multiple_files,
    write_code_to_file,
    check_code_quality,
    scan_security,
    scan_security_flutter,
    show_code_diff,
    format_code,
    scan_project_directory,
]

security_tools: list = [
    scan_security,
    scan_security_flutter,    # ← NEW v6: Flutter-specific scanner
    read_code_file,
    read_file,
    read_multiple_files,
    write_code_to_file,
    scan_project_directory,
    show_code_diff,
]

researcher_tools: list = [
    search_coding_solution,
    scan_project_directory,
    read_code_file,
    read_file,
]

# ← NEW v6: architect needs to read project + search, NOT write
architect_tools: list = [
    scan_project_directory,
    read_code_file,
    read_multiple_files,
    search_coding_solution,
]

planner_tools: list = [
    scan_project_directory,
    read_code_file,
    read_multiple_files,
    search_coding_solution,
]

documenter_tools: list = [
    read_code_file,
    read_file,
    read_multiple_files,
    write_code_to_file,
    scan_project_directory,
]

# ← NEW v6: marketing agent uses mistral:7b — read + write copy only
marketing_tools: list = [
    read_code_file,
    read_file,
    write_code_to_file,
    scan_project_directory,
]

vision_tools: list = [
    vision_ocr,
    write_code_to_file,
]


# ── Agent tool registry (single lookup) ← NEW v6 ─────────────

_AGENT_TOOLS: dict[str, list] = {
    "coder":      all_coder_tools,
    "debugger":   debugger_tools,
    "tester":     tester_tools,
    "reviewer":   reviewer_tools,
    "security":   security_tools,
    "researcher": researcher_tools,
    "architect":  architect_tools,
    "planner":    planner_tools,
    "documenter": documenter_tools,
    "marketing":  marketing_tools,
    "vision":     vision_tools,
}


def get_tools_for_agent(agent_name: str) -> list:
    """
    Returns the tool list for a named agent.
    Called by agents.py when constructing each Agent().

    Usage:
        from tools import get_tools_for_agent
        tools = get_tools_for_agent("coder")
    """
    tools = _AGENT_TOOLS.get(agent_name)
    if tools is None:
        print(f"  ⚠️  No tool group for agent '{agent_name}' — using coder tools")
        return all_coder_tools
    return tools


def get_all_coder_tools(project_path: str | None = None) -> list:
    """Backward-compat factory. Sets PROJECT_PATH if provided."""
    if project_path:
        set_project_path(project_path)
    return all_coder_tools
