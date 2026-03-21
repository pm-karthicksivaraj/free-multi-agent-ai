# ============================================================
# ollama_logger.py — macOS Terminal Logger v3 (syntax fixed)
# ============================================================
from __future__ import annotations

import os
import sys
import subprocess

from rich.console import Console

console = Console()


def _find_ollama_log() -> str | None:
    candidates = [
        "/opt/homebrew/var/log/ollama.log",
        "/usr/local/var/log/ollama.log",
        os.path.expanduser("~/.ollama/logs/server.log"),
        os.path.expanduser("~/Library/Logs/Ollama/server.log"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def _is_iterm2_running() -> bool:
    try:
        result = subprocess.run(
            ["osascript", "-e",
             'tell application "System Events" to '
             '(name of processes) contains "iTerm2"'],
            capture_output=True, text=True, timeout=3,
        )
        return result.stdout.strip().lower() == "true"
    except Exception:
        return False


def _open_new_tab_terminal(cmd: str) -> None:
    script = f'''
    tell application "Terminal"
        activate
        tell application "System Events"
            keystroke "t" using command down
        end tell
        delay 0.5
        do script "{cmd}" in front window
    end tell
    '''
    subprocess.Popen(
        ["osascript", "-e", script],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _open_new_tab_iterm2(cmd: str) -> None:
    script = f'''
    tell application "iTerm2"
        activate
        tell current window
            create tab with default profile
            tell current session
                write text "{cmd}"
            end tell
        end tell
    end tell
    '''
    subprocess.Popen(
        ["osascript", "-e", script],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _open_tab(cmd: str, label: str) -> bool:
    if sys.platform != "darwin":
        console.print(
            f"[dim]ℹ️  {label} — terminal tabs only supported on macOS[/dim]"
        )
        return False
    try:
        if _is_iterm2_running():
            _open_new_tab_iterm2(cmd)
        else:
            _open_new_tab_terminal(cmd)
        return True
    except Exception as e:
        console.print(
            f"[yellow]⚠️  Could not open terminal tab for {label}: {e}[/yellow]"
        )
        return False


def open_ollama_log_terminal(restart: bool = False) -> None:
    log_path = _find_ollama_log()

    if log_path is None:
        restart  = True
        log_path = "/opt/homebrew/var/log/ollama.log"
        console.print("[dim]🐙 Ollama log not found — starting Ollama[/dim]")

    restart_block = (
        "echo 'Restarting Ollama with debug logging...'; "
        "brew services stop ollama 2>/dev/null; "
        "sleep 1; "
        "OLLAMA_DEBUG=1 brew services start ollama; "
        "sleep 2; "
    ) if restart else ""

    cmd = (
        "echo 'OLLAMA LIVE LOG'; "
        "echo ''; "
        f"{restart_block}"
        f"tail -f {log_path}"
    )

    ok = _open_tab(cmd, "Ollama log")
    if ok:
        console.print(f"[dim]🐙 Ollama log terminal opened → {log_path}[/dim]")


def open_model_monitor() -> None:
    """
    Live monitor for LM Studio + Ollama — refreshes every 3s.
    FIX: uses parts list joined with '; ' — no unclosed parentheses.
    """

    # Each poll is a flat string — no multi-line tuple concatenation
    lmstudio_poll = (
        "curl -s http://localhost:1234/v1/models"
        " | python3 -c \\"
        "import sys,json;d=json.load(sys.stdin);ms=d.get('data',[]);"
        "[print('  LM Studio: '+m['id']) for m in ms]"
        " if ms else print('  LM Studio: idle')\\"
    )

    ollama_poll = (
        "curl -s http://localhost:11434/api/ps"
        " | python3 -c \\"
        "import sys,json;d=json.load(sys.stdin);ms=d.get('models',[]);"
        "[print('  Ollama: '+m['name']+' running') for m in ms]"
        " if ms else print('  Ollama: idle')\\"
    )

    # Build full shell command from a clean list — no nesting issues
    parts = [
        "echo 'MODEL ACTIVITY MONITOR'",
        "echo 'LM Studio:1234  Ollama:11434  refreshes every 3s'",
        "echo ''",
        "while true; do",
        "  echo '--- '$(date '+%H:%M:%S')'  ---'",
        f"  {lmstudio_poll}",
        f"  {ollama_poll}",
        "  sleep 3",
        "done",
    ]
    cmd = "; ".join(parts)

    ok = _open_tab(cmd, "Model monitor")
    if ok:
        console.print("[dim]📊 Model activity monitor opened[/dim]")


def open_lmstudio_log_terminal() -> None:
    """Alias for backward compatibility with old main.py imports."""
    open_model_monitor()
