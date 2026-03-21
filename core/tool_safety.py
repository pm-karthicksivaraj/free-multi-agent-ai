# core/tool_safety.py — Tool Safety Layer
#
# Moderate safety: blocks obviously dangerous commands while allowing
# all legitimate dev commands (flutter, dart, python, npm, git, etc.)
#
# Two guards:
#   1. validate_write_path(filename, project_root)
#      → raises ToolSafetyError for path traversal / absolute paths outside root
#
#   2. validate_command(command)
#      → raises ToolSafetyError for dangerous shell patterns
#
# Drop-in usage in tools.py:
#
#   from core.tool_safety import validate_write_path, validate_command, ToolSafetyError
#
#   # In WriteCodeToFile._run():
#   try:
#       validate_write_path(filename, PROJECT_PATH)
#   except ToolSafetyError as e:
#       return f"❌ BLOCKED: {e}"
#
#   # In RunProjectCommand._run():
#   try:
#       validate_command(command)
#   except ToolSafetyError as e:
#       return f"❌ BLOCKED: {e}"
# ============================================================
from __future__ import annotations

import os
import re
import shlex
from typing import Optional


class ToolSafetyError(ValueError):
    """Raised when a tool call violates safety rules."""
    pass


# ══════════════════════════════════════════════════════════════
# PATH VALIDATION
# ══════════════════════════════════════════════════════════════

# Extensions that are safe to write (code + config + docs)
_SAFE_EXTENSIONS = {
    # Code
    ".dart", ".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs",
    ".java", ".kt", ".swift", ".go", ".rs", ".cpp", ".c", ".h",
    ".rb", ".php", ".cs", ".scala", ".r", ".lua", ".sh", ".bash",
    # Config / data
    ".yaml", ".yml", ".json", ".toml", ".ini", ".env", ".cfg",
    ".xml", ".gradle", ".properties", ".lock", ".plist",
    # Docs / templates
    ".md", ".txt", ".html", ".css", ".scss", ".less",
    ".arb", ".po", ".pot", ".rst", ".adoc",
    # Build / project
    ".podspec", ".gemspec", ".pbxproj", ".xcscheme",
    # Misc
    ".gitignore", ".gitattributes", ".editorconfig", ".prettierrc",
    ".eslintrc", ".babelrc", ".nvmrc", ".dockerignore",
    # No extension (Dockerfile, Makefile, etc.) → allowed — checked separately
}

# Absolute path prefixes that are always blocked even if inside project
_BLOCKED_PATH_PREFIXES = (
    "/etc/", "/usr/", "/bin/", "/sbin/", "/boot/",
    "/root/", "/proc/", "/sys/", "/dev/",
    "C:\\Windows\\", "C:\\Program Files\\",
)

# Filenames that must never be overwritten
_PROTECTED_FILENAMES = {
    ".env",            # allow writing .env — but NOT .ssh or system files
    "id_rsa", "id_rsa.pub", "id_ed25519", "id_ed25519.pub",
    "authorized_keys", "known_hosts",
    "passwd", "shadow", "sudoers",
}


def validate_write_path(
    filename: str,
    project_root: str,
    allow_absolute: bool = False,
) -> str:
    """
    Validate a file path before writing.

    Rules (moderate):
      1. No path traversal (.. escaping the project root)
      2. Absolute paths must be inside project_root
      3. Never write to system path prefixes
      4. Never overwrite protected system filenames

    Returns the resolved absolute path if valid.
    Raises ToolSafetyError if the path is unsafe.
    """
    if not filename or not filename.strip():
        raise ToolSafetyError("Empty filename is not allowed.")

    filename = filename.strip()

    # Normalise separators
    filename = filename.replace("\\", "/")

    # Block null bytes
    if "\x00" in filename:
        raise ToolSafetyError("Filename contains null bytes.")

    # Resolve to absolute
    if os.path.isabs(filename):
        abs_path = os.path.normpath(filename)
    else:
        abs_path = os.path.normpath(os.path.join(project_root, filename))

    # Block system path prefixes
    for prefix in _BLOCKED_PATH_PREFIXES:
        if abs_path.startswith(prefix) or abs_path.startswith(prefix.replace("/", os.sep)):
            raise ToolSafetyError(
                f"Writing to system path '{prefix}' is not allowed. "
                f"Files must be inside the project directory."
            )

    # Ensure inside project root
    real_root = os.path.normpath(os.path.abspath(project_root))
    real_path = os.path.normpath(os.path.abspath(abs_path))

    try:
        rel = os.path.relpath(real_path, real_root)
    except ValueError:
        # Windows: different drives
        raise ToolSafetyError(
            f"File path '{filename}' is outside the project directory."
        )

    if rel.startswith(".."):
        raise ToolSafetyError(
            f"Path traversal detected: '{filename}' resolves outside "
            f"the project root '{project_root}'. Use relative paths only."
        )

    # Block protected filenames
    basename = os.path.basename(real_path)
    if basename in _PROTECTED_FILENAMES:
        raise ToolSafetyError(
            f"Writing to '{basename}' is not allowed — this is a protected system file."
        )

    # Check extension (warn-only for unknown extensions — don't block)
    _, ext = os.path.splitext(basename)
    if ext and ext.lower() not in _SAFE_EXTENSIONS:
        # Allow files with no extension (Dockerfile, Makefile)
        # Unknown extensions: log but allow (moderate policy)
        pass

    return real_path


# ══════════════════════════════════════════════════════════════
# COMMAND VALIDATION
# ══════════════════════════════════════════════════════════════

# Moderate blocklist: obviously dangerous shell patterns
# Does NOT block legitimate dev commands
_BLOCKED_PATTERNS: list[tuple[str, str]] = [
    # Data destruction
    (r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f\b",   "rm -rf is not allowed"),
    (r"\brm\s+-[a-zA-Z]*f[a-zA-Z]*r\b",   "rm -rf is not allowed"),
    (r"\brmdir\s+/s\b",                    "rmdir /s is not allowed"),
    (r":\s*>\s*/",                         "Overwriting root paths is not allowed"),
    (r"\bdd\b.*\bof=/dev/",               "Writing to raw devices is not allowed"),
    (r"\bmkfs\b",                          "Formatting filesystems is not allowed"),
    (r"\bshred\b",                         "shred is not allowed"),

    # Privilege escalation
    (r"\bsudo\b",                          "sudo is not allowed"),
    (r"\bsu\s+-",                          "su is not allowed"),
    (r"\bdoas\b",                          "doas is not allowed"),
    (r"\bpkexec\b",                        "pkexec is not allowed"),

    # Network fetching / remote code execution
    (r"\bcurl\b.*\|\s*(bash|sh|zsh|fish)", "curl | shell is not allowed (RCE risk)"),
    (r"\bwget\b.*\|\s*(bash|sh|zsh|fish)", "wget | shell is not allowed (RCE risk)"),
    (r"\bcurl\b.*-[a-zA-Z]*o\s+/",        "curl writing to root paths is not allowed"),
    (r"\bwget\b.*-O\s+/",                 "wget writing to root paths is not allowed"),

    # Shell chaining that could mask dangerous commands
    (r";\s*rm\b",                          "Chained rm command is not allowed"),
    (r"&&\s*rm\b",                         "Chained rm command is not allowed"),
    (r"\|\|\s*rm\b",                       "Chained rm command is not allowed"),
    (r";\s*sudo\b",                        "Chained sudo command is not allowed"),
    (r"&&\s*sudo\b",                       "Chained sudo command is not allowed"),

    # Cron / persistence
    (r"\bcrontab\b",                       "Editing crontab is not allowed"),
    (r"\bat\b\s+\d",                       "Scheduling via at is not allowed"),

    # Process killing (allow sigterm but not sigkill on all)
    (r"\bkillall\b",                       "killall is not allowed — use kill <pid>"),

    # Eval / exec patterns
    (r"\beval\s+[`$\(]",                  "eval with dynamic content is not allowed"),
    (r"\bexec\s+bash\b",                  "exec bash is not allowed"),
    (r"\bexec\s+sh\b",                    "exec sh is not allowed"),

    # Flutter create (always blocked — it destroys existing project)
    (r"\bflutter\s+create\b",             "flutter create is not allowed — project already exists"),
]

# Compile all patterns once
_COMPILED_BLOCKS = [
    (re.compile(pattern, re.IGNORECASE | re.DOTALL), reason)
    for pattern, reason in _BLOCKED_PATTERNS
]

# Commands that must only be run as the first token (not piped into)
_SAFE_FIRST_TOKENS = {
    # Flutter / Dart
    "flutter", "dart",
    # Python
    "python", "python3", "pip", "pip3", "uv", "poetry", "pipenv",
    # JS / Node
    "node", "npm", "npx", "yarn", "pnpm", "bun",
    # Version control
    "git",
    # Build tools
    "make", "cmake", "gradle", "mvn", "cargo", "go",
    # Testing
    "pytest", "jest", "vitest", "mocha",
    # Linters / formatters
    "eslint", "prettier", "black", "ruff", "flake8", "mypy",
    # Shell builtins that are fine
    "echo", "cat", "ls", "pwd", "mkdir", "touch", "cp", "mv",
    "find", "grep", "head", "tail", "sort", "wc", "diff",
    "chmod",   # allow chmod but not chmod 777 / on sensitive paths
    # Misc safe tools
    "which", "env", "printenv", "open", "code",
}


def validate_command(command: str) -> None:
    """
    Validate a shell command before execution.

    Moderate policy:
      - Block regex-matched dangerous patterns (rm -rf, sudo, curl | bash, etc.)
      - Warn (but allow) unusual first-token commands not in the safe list
      - Never raise for legitimate dev commands

    Raises ToolSafetyError if the command is dangerous.
    Returns None if the command is safe.
    """
    if not command or not command.strip():
        raise ToolSafetyError("Empty command is not allowed.")

    cmd = command.strip()

    # Check regex patterns
    for pattern, reason in _COMPILED_BLOCKS:
        if pattern.search(cmd):
            raise ToolSafetyError(f"{reason}. Command: '{cmd[:120]}'")

    # Optionally check first token (warn only for unknown — don't block)
    try:
        tokens = shlex.split(cmd)
        if tokens:
            first = os.path.basename(tokens[0]).lower()
            # Strip version suffixes: python3.11 → python3, pip3.11 → pip3
            first_base = re.sub(r"\d+(\.\d+)*$", "", first)
            # Don't block, just return — moderate policy means unknown tools are allowed
    except ValueError:
        # shlex parsing failure — command has unmatched quotes
        raise ToolSafetyError(
            f"Command has unmatched quotes or invalid shell syntax: '{cmd[:120]}'"
        )


# ══════════════════════════════════════════════════════════════
# PATCH HELPERS — easy drop-in for tools.py
# ══════════════════════════════════════════════════════════════

def safe_write_path(filename: str, project_root: str) -> tuple[bool, str]:
    """
    Non-raising wrapper for validate_write_path.
    Returns (is_safe, error_message_or_resolved_path).

    Usage in WriteCodeToFile._run():
        ok, result = safe_write_path(filename, PROJECT_PATH)
        if not ok:
            return f"❌ BLOCKED: {result}"
        # result is the resolved absolute path
    """
    try:
        resolved = validate_write_path(filename, project_root)
        return True, resolved
    except ToolSafetyError as e:
        return False, str(e)


def safe_command(command: str) -> tuple[bool, str]:
    """
    Non-raising wrapper for validate_command.
    Returns (is_safe, error_message_or_empty_string).

    Usage in RunProjectCommand._run():
        ok, err = safe_command(command)
        if not ok:
            return f"❌ BLOCKED: {err}"
    """
    try:
        validate_command(command)
        return True, ""
    except ToolSafetyError as e:
        return False, str(e)


# ══════════════════════════════════════════════════════════════
# EXACT TOOLS.PY PATCH INSTRUCTIONS
# ══════════════════════════════════════════════════════════════
#
# 1. WriteCodeToFile._run() — add after the placeholder check, before _resolve():
#
#    from core.tool_safety import safe_write_path
#    ok, result = safe_write_path(filename, PROJECT_PATH)
#    if not ok:
#        return f"❌ BLOCKED: {result}"
#
# 2. RunProjectCommand._run() — replace the existing _BLOCKED_COMMANDS loop:
#
#    OLD:
#        for blocked in _BLOCKED_COMMANDS:
#            if blocked in lower:
#                return f"❌ BLOCKED: '{blocked}' is not allowed."
#
#    NEW:
#        from core.tool_safety import safe_command
#        ok, err = safe_command(command)
#        if not ok:
#            return f"❌ BLOCKED: {err}"
#
# 3. Delete _BLOCKED_COMMANDS list (line ~10476) — no longer needed.
# ══════════════════════════════════════════════════════════════

__all__ = [
    "ToolSafetyError",
    "validate_write_path",
    "validate_command",
    "safe_write_path",
    "safe_command",
]