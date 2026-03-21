#!/usr/bin/env python3
# ============================================================
# screen_recorder.py — Cross-platform desktop screen recorder v2
# Supports: macOS (avfoundation) · Linux (x11grab / pipewire) ·
#           Windows (gdigrab)
#
# Changes from v1:
# 1.  Cross-platform support added — Linux (x11grab + pipewire)
#     and Windows (gdigrab)
#     FIX: v1 only worked on macOS avfoundation
# 2.  All imports guarded with ImportError fallbacks
#     FIX: v1 hard imports crashed if rich not installed
# 3.  _detect_method() added — priority chain:
#     ffmpeg → screencapture (macOS) → none
#     FIX: v1 only checked ffmpeg via 'which' — no fallback
# 4.  _detect_display() added — Linux DISPLAY / WAYLAND_DISPLAY
#     auto-detection with pipewire fallback
#     FIX: v1 had no Linux display detection at all
# 5.  _detect_screen_index() added — macOS avfoundation device list
#     auto-selects primary display index (not hardcoded "1")
#     FIX: v1 hardcoded "1:none" — broke on systems where
#          primary display is index 0 or 2
# 6.  start() hardened:
#     - Pre-flight checks before Popen
#     - stderr captured to temp log file for diagnostics
#     - 1.5s startup delay + poll() to confirm process alive
#     - Returns bool: True if recording started, False if failed
#     FIX: v1 silently failed — Popen with DEVNULL stderr hid all
#          errors; no return value; no startup confirmation
# 7.  stop() hardened:
#     - SIGINT → 8s wait → SIGTERM → 3s wait → SIGKILL
#     - File size validation after stop
#     - Returns saved filepath or "" on failure
#     - Reads stderr log for diagnostics on empty file
#     FIX: v1 5s timeout then kill — left corrupt .mp4 on timeout
# 8.  get_status() added — returns dict with all recorder state
#     FIX: v1 had no way to query recorder state
# 9.  get_preview_cmd() added — returns shell command to open
#     the saved file in the platform's default video player
#     FIX: v1 had no preview support
# 10. _cleanup_old_recordings() added — deletes recordings older
#     than N days to prevent disk fill on long sessions
#     FIX: v1 accumulated recordings forever with no cleanup
# 11. context manager support added (__enter__ / __exit__)
#     Allows: with ScreenRecorder() as rec: rec.start()
#     FIX: v1 had no context manager — stop() could be missed
# 12. duration property added — live elapsed seconds while recording
#     FIX: v1 had no duration tracking
# 13. save_dir now configurable via constructor or
#     SCREEN_RECORDER_DIR env var
#     FIX: v1 hardcoded ~/Desktop/ai-recordings
# 14. fps, crf, preset now configurable via constructor
#     FIX: v1 hardcoded 15fps/28crf/ultrafast — no tuning possible
# 15. _write_stderr_log() + _read_stderr_log() added —
#     ffmpeg stderr captured to .log file alongside .mp4
#     FIX: v1 discarded all ffmpeg stderr — no diagnostics
# 16. split() added — stop + immediately restart new recording
#     Useful for long pipeline sessions → multiple shorter clips
#     FIX: v1 had no split/segment support
# 17. list_recordings() added — returns sorted list of all
#     saved recordings in save_dir with size and duration metadata
#     FIX: v1 had no way to enumerate saved recordings
# 18. Rich fallback: all console.print wrapped in _print()
#     FIX: v1 crashed without rich installed
# ============================================================
from __future__ import annotations

import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

# ── Rich UI (graceful fallback) ───────────────────────────────
try:
    from rich.console import Console
    from rich.table   import Table
    from rich.panel   import Panel
    from rich         import box
    _RICH   = True
    console = Console()
except ImportError:
    _RICH   = False
    console = None


# ══════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════

def _print(msg: str, *, dim: bool = False) -> None:
    """Print with Rich markup if available, else stripped plain text."""
    if _RICH and console:
        console.print(msg)
    else:
        print(re.sub(r"\[/?[^\]]+\]", "", msg))


def _size_str(path: str) -> str:
    """Return human-readable file size string."""
    try:
        b = os.path.getsize(path)
        for unit in ("B", "KB", "MB", "GB"):
            if b < 1024:
                return f"{b:.1f} {unit}"
            b /= 1024
        return f"{b:.1f} TB"
    except OSError:
        return "0 B"


# ══════════════════════════════════════════════════════════════
# SCREEN RECORDER
# ══════════════════════════════════════════════════════════════

class ScreenRecorder:
    """
    Cross-platform desktop screen recorder.

    Backends (in priority order):
      1. ffmpeg avfoundation — macOS
      2. ffmpeg x11grab      — Linux (Xorg)
      3. ffmpeg kmsgrab/pipewire — Linux (Wayland, experimental)
      4. ffmpeg gdigrab      — Windows
      5. macOS screencapture — macOS fallback (no ffmpeg)
      6. none                — graceful no-op

    Usage (explicit):
      rec = ScreenRecorder()
      rec.start()
      # ... do work ...
      path = rec.stop()

    Usage (context manager):
      with ScreenRecorder() as rec:
          rec.start()
          # ... do work ...
      # stop() called automatically on __exit__

    Usage (headless / scripted):
      rec = ScreenRecorder(fps=10, crf=32, auto_cleanup_days=3)
      if rec.start():
          run_pipeline()
          path = rec.stop()
    """

    # ── Defaults ──────────────────────────────────────────────
    _DEFAULT_FPS    = 15
    _DEFAULT_CRT    = 28
    _DEFAULT_PRESET = "ultrafast"

    def __init__(
        self,
        save_dir:          Optional[str] = None,
        fps:               int           = _DEFAULT_FPS,
        crf:               int           = _DEFAULT_CRT,
        preset:            str           = _DEFAULT_PRESET,
        auto_cleanup_days: int           = 30,
        prefix:            str           = "ai_run",
    ) -> None:
        """
        Args:
            save_dir:          Directory for recordings.
                               Defaults to SCREEN_RECORDER_DIR env var
                               or ~/Desktop/ai-recordings.
            fps:               Frames per second (5–60). Default 15.
            crf:               H.264 quality factor (0=lossless, 51=worst).
                               Default 28 — good quality, small file.
            preset:            ffmpeg encoding preset. ultrafast/medium/slow.
                               Default ultrafast — minimal CPU impact.
            auto_cleanup_days: Auto-delete recordings older than N days.
                               0 = never auto-delete.
            prefix:            Filename prefix for recordings.
        """
        self._fps     = max(1, min(fps, 60))
        self._crf     = max(0, min(crf, 51))
        self._preset  = preset if preset in (
            "ultrafast", "superfast", "veryfast", "faster",
            "fast", "medium", "slow", "veryslow"
        ) else "ultrafast"
        self._prefix           = prefix
        self._auto_cleanup_days = auto_cleanup_days

        # ── Save directory ────────────────────────────────────
        env_dir = os.environ.get("SCREEN_RECORDER_DIR", "")
        self._save_dir = (
            save_dir
            or (env_dir if env_dir else None)
            or os.path.join(os.path.expanduser("~"), "Desktop", "ai-recordings")
        )

        # ── State ─────────────────────────────────────────────
        self._process:      Optional[subprocess.Popen] = None
        self._filepath:     str  = ""
        self._stderr_log:   str  = ""
        self._start_time:   Optional[float] = None
        self._active:       bool = False
        self._method:       str  = self._detect_method()
        self._screen_index: str  = ""   # resolved in start()

        # ── Thread lock for multi-threaded safety ─────────────
        self._lock = threading.Lock()

    # ══════════════════════════════════════════════════════════
    # DETECTION
    # ══════════════════════════════════════════════════════════

    def _detect_method(self) -> str:
        """
        Detect best available screen recording method.
        Priority: ffmpeg → screencapture → none.
        FIX v1: only checked ffmpeg via 'which' with no fallback.
        """
        if shutil.which("ffmpeg"):
            return "ffmpeg"
        if platform.system() == "Darwin" and shutil.which("screencapture"):
            return "screencapture"
        return "none"

    def _detect_screen_index(self) -> str:
        """
        Auto-detect macOS avfoundation primary display index.
        FIX v1: hardcoded '1:none' — failed when primary is index 0 or 2.

        Runs: ffmpeg -f avfoundation -list_devices true -i ""
        Parses output for first '[0]' or '[1]' line containing 'Capture'.
        Falls back to '1:none' if detection fails.
        """
        if platform.system() != "Darwin":
            return ""
        try:
            result = subprocess.run(
                ["ffmpeg", "-f", "avfoundation", "-list_devices",
                 "true", "-i", ""],
                capture_output=True, text=True, timeout=8,
            )
            # ffmpeg prints device list to stderr
            output = result.stderr or ""
            # Find lines like: [AVFoundation indev @ ...] [0] Capture screen 0
            pattern = re.compile(
                r"\[(\d+)\]\s+(?:Capture screen|Capture|Display)",
                re.IGNORECASE,
            )
            for line in output.splitlines():
                m = pattern.search(line)
                if m:
                    idx = m.group(1)
                    _print(f"[dim]🎥 Auto-detected display index: {idx}[/dim]")
                    return f"{idx}:none"
        except Exception:
            pass
        # Safe fallback
        _print("[dim]🎥 Display index detection failed — using default '1:none'[/dim]")
        return "1:none"

    def _detect_display(self) -> str:
        """
        Detect Linux display for x11grab.
        FIX v1: no Linux support at all.
        Returns DISPLAY env var or ':0' default.
        """
        return os.environ.get("DISPLAY", ":0")

    def _is_wayland(self) -> bool:
        """Check if running under Wayland (Linux)."""
        return bool(os.environ.get("WAYLAND_DISPLAY"))

    # ══════════════════════════════════════════════════════════
    # COMMAND BUILDERS
    # ══════════════════════════════════════════════════════════

    def _build_ffmpeg_cmd(self, output_path: str) -> list[str]:
        """
        Build platform-specific ffmpeg command.
        FIX v1: only macOS avfoundation — no Linux or Windows support.
        """
        system = platform.system()

        if system == "Darwin":
            # macOS: AVFoundation screen capture
            return [
                "ffmpeg", "-y",
                "-f",          "avfoundation",
                "-capture_cursor",        "1",
                "-capture_mouse_clicks",  "1",
                "-framerate",  str(self._fps),
                "-i",          self._screen_index or "1:none",
                "-vcodec",     "libx264",
                "-preset",     self._preset,
                "-crf",        str(self._crf),
                "-pix_fmt",    "yuv420p",
                "-movflags",   "+faststart",  # web-optimised MP4
                output_path,
            ]

        elif system == "Linux":
            if self._is_wayland():
                # Wayland: pipewire (requires libavcodec pipewire support)
                # Experimental — may need: ffmpeg -f pipewire -i ...
                _print("[yellow]⚠️  Wayland detected — using pipewire capture (experimental)[/yellow]")
                return [
                    "ffmpeg", "-y",
                    "-f",       "pipewire",
                    "-i",       "0",
                    "-r",       str(self._fps),
                    "-vcodec",  "libx264",
                    "-preset",  self._preset,
                    "-crf",     str(self._crf),
                    "-pix_fmt", "yuv420p",
                    output_path,
                ]
            else:
                # Xorg: x11grab
                display = self._detect_display()
                # Get screen resolution for x11grab size parameter
                resolution = self._get_screen_resolution_linux()
                return [
                    "ffmpeg", "-y",
                    "-f",         "x11grab",
                    "-r",         str(self._fps),
                    "-s",         resolution,
                    "-i",         f"{display}+0,0",
                    "-draw_mouse", "1",
                    "-vcodec",    "libx264",
                    "-preset",    self._preset,
                    "-crf",       str(self._crf),
                    "-pix_fmt",   "yuv420p",
                    output_path,
                ]

        elif system == "Windows":
            # Windows: gdigrab desktop capture
            return [
                "ffmpeg", "-y",
                "-f",          "gdigrab",
                "-framerate",  str(self._fps),
                "-draw_mouse", "1",
                "-i",          "desktop",
                "-vcodec",     "libx264",
                "-preset",     self._preset,
                "-crf",        str(self._crf),
                "-pix_fmt",    "yuv420p",
                "-movflags",   "+faststart",
                output_path,
            ]

        else:
            _print(f"[yellow]⚠️  Unsupported platform: {system}[/yellow]")
            return []

    def _get_screen_resolution_linux(self) -> str:
        """
        Detect screen resolution on Linux for x11grab -s parameter.
        Returns 'WxH' string e.g. '1920x1080'. Falls back to '1920x1080'.
        """
        try:
            result = subprocess.run(
                ["xdpyinfo"],
                capture_output=True, text=True, timeout=5,
            )
            m = re.search(r"dimensions:\s+(\d+x\d+)", result.stdout)
            if m:
                return m.group(1)
        except Exception:
            pass
        try:
            result = subprocess.run(
                ["xrandr", "--current"],
                capture_output=True, text=True, timeout=5,
            )
            m = re.search(r"current (\d+) x (\d+)", result.stdout)
            if m:
                return f"{m.group(1)}x{m.group(2)}"
        except Exception:
            pass
        return "1920x1080"

    # ══════════════════════════════════════════════════════════
    # CORE API
    # ══════════════════════════════════════════════════════════

    def start(self) -> bool:
        """
        Start screen recording.

        Returns:
            True  — recording started successfully
            False — unavailable or failed (check logs)

        FIX v1:
          - No return value — caller couldn't know if it worked
          - stderr discarded — no diagnostics on failure
          - No startup confirmation — process could die immediately
          - Hardcoded screen index '1' — failed on some Macs
        """
        with self._lock:
            if self._active:
                _print("[yellow]⚠️  Recording already in progress[/yellow]")
                return False

            if self._method == "none":
                _print(
                    "[yellow]⚠️  No screen recorder available.\n"
                    "    macOS: brew install ffmpeg\n"
                    "    Linux: sudo apt install ffmpeg\n"
                    "    Windows: download ffmpeg from ffmpeg.org[/yellow]"
                )
                return False

            # ── Ensure save directory exists ──────────────────
            try:
                os.makedirs(self._save_dir, exist_ok=True)
            except OSError as e:
                _print(f"[red]❌ Cannot create save directory: {e}[/red]")
                return False

            # ── Auto-detect screen index (macOS) ─────────────
            if platform.system() == "Darwin" and not self._screen_index:
                self._screen_index = self._detect_screen_index()

            # ── Build output path ─────────────────────────────
            ts             = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            ext            = ".mp4" if self._method == "ffmpeg" else ".mov"
            filename       = f"{self._prefix}_{ts}{ext}"
            self._filepath = os.path.join(self._save_dir, filename)

            # ── Auto-cleanup old recordings before starting ───
            if self._auto_cleanup_days > 0:
                self._cleanup_old_recordings(self._auto_cleanup_days)

            # ── ffmpeg method ─────────────────────────────────
            if self._method == "ffmpeg":
                return self._start_ffmpeg()

            # ── screencapture fallback (macOS only) ───────────
            elif self._method == "screencapture":
                return self._start_screencapture()

        return False

    def _start_ffmpeg(self) -> bool:
        """Start ffmpeg recording subprocess."""
        cmd = self._build_ffmpeg_cmd(self._filepath)
        if not cmd:
            return False

        # ── stderr log file for diagnostics ──────────────────
        self._stderr_log = self._filepath.replace(".mp4", "_ffmpeg.log")

        try:
            stderr_file = open(self._stderr_log, "w")
        except OSError:
            stderr_file = subprocess.DEVNULL

        try:
            self._process = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=stderr_file,
            )
        except FileNotFoundError:
            _print("[red]❌ ffmpeg not found — install: brew install ffmpeg[/red]")
            return False
        except Exception as exc:
            _print(f"[red]❌ Failed to start ffmpeg: {exc}[/red]")
            return False

        # ── Confirm process alive after 1.5s startup delay ───
        # FIX v1: no startup confirmation — silent early exits
        time.sleep(1.5)
        if self._process.poll() is not None:
            # Process died immediately — read stderr for reason
            diag = self._read_stderr_log()
            _print(
                f"[red]❌ ffmpeg exited immediately (code {self._process.returncode})\n"
                f"   Diagnostics: {diag[:300]}[/red]"
            )
            return False

        self._active     = True
        self._start_time = time.time()
        _print(f"[dim]🎥 Recording started ({self._method} · "
               f"{self._fps}fps · crf{self._crf}) → {self._filepath}[/dim]")
        return True

    def _start_screencapture(self) -> bool:
        """
        macOS screencapture -V fallback (no ffmpeg).
        FIX v1: no screencapture fallback at all.
        """
        self._filepath = self._filepath.replace(".mp4", ".mov")
        try:
            # screencapture -V <max_secs> <output>
            # Use 18000s (5h) as effectively unlimited
            self._process = subprocess.Popen(
                ["screencapture", "-V", "18000", self._filepath],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception as exc:
            _print(f"[red]❌ screencapture failed: {exc}[/red]")
            return False

        time.sleep(1.0)
        if self._process.poll() is not None:
            _print("[red]❌ screencapture exited immediately[/red]")
            return False

        self._active     = True
        self._start_time = time.time()
        _print(f"[dim]🎥 Recording started (screencapture .mov) → {self._filepath}[/dim]")
        return True

    def stop(self) -> str:
        """
        Stop screen recording gracefully.

        Sequence:
          SIGINT → wait 8s → SIGTERM → wait 3s → SIGKILL
          Validates output file size after stop.

        Returns:
            Saved file path on success, "" on failure.

        FIX v1:
          - Only SIGINT → 5s timeout → kill — left corrupt file on timeout
          - No file size validation — returned path even for 0-byte files
          - No return value — caller couldn't get saved path
          - No diagnostics from stderr log
        """
        with self._lock:
            if not self._active or self._process is None:
                return ""

            _print("[dim]🎥 Stopping recording...[/dim]")

            # ── Graceful stop sequence ────────────────────────
            try:
                # Stage 1: SIGINT — clean ffmpeg flush + moov atom write
                if self._process.poll() is None:
                    self._process.send_signal(signal.SIGINT)
                try:
                    self._process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    # Stage 2: SIGTERM
                    _print("[yellow]⚠️  SIGINT timeout — sending SIGTERM[/yellow]")
                    try:
                        self._process.send_signal(signal.SIGTERM)
                        self._process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        # Stage 3: SIGKILL
                        _print("[yellow]⚠️  SIGTERM timeout — killing process[/yellow]")
                        self._process.kill()
                        self._process.wait(timeout=3)

            except ProcessLookupError:
                pass   # process already gone
            except Exception as exc:
                _print(f"[yellow]⚠️  Stop error: {exc}[/yellow]")
            finally:
                self._active = False

            # ── Validate output file ──────────────────────────
            # FIX v1: no validation — returned path for 0-byte files
            if not os.path.exists(self._filepath):
                diag = self._read_stderr_log()
                _print(
                    f"[red]❌ Recording file not found: {self._filepath}\n"
                    f"   ffmpeg log: {diag[:300]}[/red]"
                )
                return ""

            size = os.path.getsize(self._filepath)
            if size < 1024:   # < 1 KB = effectively empty
                diag = self._read_stderr_log()
                _print(
                    f"[red]❌ Recording file too small ({size} bytes) — "
                    f"likely failed to capture.\n"
                    f"   ffmpeg log: {diag[:400]}[/red]"
                )
                return ""

            # ── Success ───────────────────────────────────────
            duration = self.elapsed_str
            size_str = _size_str(self._filepath)
            _print(
                f"[green]✅ Recording saved → {self._filepath}\n"
                f"   Duration: {duration} · Size: {size_str}[/green]"
            )
            return self._filepath

    def split(self) -> str:
        """
        Stop current recording and immediately start a new one.
        Returns path of the completed segment.
        Useful for long pipeline sessions → multiple shorter clips.
        FIX v1: no split/segment support.
        """
        completed = self.stop()
        time.sleep(0.5)
        self.start()
        return completed

    # ══════════════════════════════════════════════════════════
    # PROPERTIES
    # ══════════════════════════════════════════════════════════

    @property
    def available(self) -> bool:
        """True if a recording backend is available."""
        return self._method != "none"

    @property
    def is_recording(self) -> bool:
        """True if recording is currently active."""
        return self._active and (
            self._process is not None and
            self._process.poll() is None
        )

    @property
    def filepath(self) -> str:
        """Path to the current/last recording file."""
        return self._filepath

    @property
    def method(self) -> str:
        """Active recording method: ffmpeg | screencapture | none."""
        return self._method

    @property
    def elapsed_secs(self) -> float:
        """Seconds elapsed since recording started. 0 if not recording."""
        if self._start_time is None:
            return 0.0
        return time.time() - self._start_time

    @property
    def elapsed_str(self) -> str:
        """Human-readable elapsed time: '2m 34s'."""
        total = int(self.elapsed_secs)
        mins, secs = divmod(total, 60)
        hrs,  mins = divmod(mins, 60)
        if hrs:
            return f"{hrs}h {mins}m {secs}s"
        if mins:
            return f"{mins}m {secs}s"
        return f"{secs}s"

    # ══════════════════════════════════════════════════════════
    # STATUS + DIAGNOSTICS
    # ══════════════════════════════════════════════════════════

    def get_status(self) -> dict:
        """
        Return full recorder state as a dict.
        FIX v1: no way to query recorder state.
        """
        return {
            "method":       self._method,
            "available":    self.available,
            "is_recording": self.is_recording,
            "filepath":     self._filepath,
            "elapsed_secs": round(self.elapsed_secs, 1),
            "elapsed_str":  self.elapsed_str,
            "fps":          self._fps,
            "crf":          self._crf,
            "preset":       self._preset,
            "save_dir":     self._save_dir,
            "platform":     platform.system(),
            "ffmpeg_path":  shutil.which("ffmpeg") or "not found",
        }

    def print_status(self) -> None:
        """Print a formatted status panel."""
        s = self.get_status()
        indicator = (
            "[green]🔴 RECORDING[/green]"
            if s["is_recording"] else
            "[dim]⏹  Stopped[/dim]"
        )
        if _RICH and console:
            t = Table(box=None, show_header=False, padding=(0, 1))
            t.add_column(style="bold cyan", width=18)
            t.add_column(style="white")
            t.add_row("Status",    indicator)
            t.add_row("Method",    s["method"])
            t.add_row("Platform",  s["platform"])
            t.add_row("ffmpeg",    s["ffmpeg_path"])
            t.add_row("Settings",  f"{s['fps']}fps · crf{s['crf']} · {s['preset']}")
            t.add_row("Save dir",  s["save_dir"])
            if s["is_recording"]:
                t.add_row("Elapsed",   s["elapsed_str"])
                t.add_row("File",      os.path.basename(s["filepath"]))
            console.print(Panel(t, title="Screen Recorder", border_style="cyan"))
        else:
            for k, v in s.items():
                print(f"  {k:<16} {v}")

    def get_preview_cmd(self) -> str:
        """
        Return shell command to open saved recording in default player.
        FIX v1: no preview support.
        """
        if not self._filepath or not os.path.exists(self._filepath):
            return ""
        system = platform.system()
        if system == "Darwin":
            return f"open '{self._filepath}'"
        elif system == "Linux":
            player = shutil.which("mpv") or shutil.which("vlc") or "xdg-open"
            return f"{player} '{self._filepath}'"
        elif system == "Windows":
            return f'start "" "{self._filepath}"'
        return ""

    def _read_stderr_log(self) -> str:
        """Read ffmpeg stderr log for diagnostics."""
        if not self._stderr_log or not os.path.exists(self._stderr_log):
            return "no log available"
        try:
            return Path(self._stderr_log).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return "could not read log"

    # ══════════════════════════════════════════════════════════
    # RECORDING LIBRARY
    # ══════════════════════════════════════════════════════════

    def list_recordings(self) -> list[dict]:
        """
        Return sorted list of all recordings in save_dir.
        Each entry: {path, filename, size_bytes, size_str, mtime, age_days}
        FIX v1: no way to enumerate saved recordings.
        """
        if not os.path.isdir(self._save_dir):
            return []
        entries = []
        for fname in sorted(os.listdir(self._save_dir)):
            if not fname.endswith((".mp4", ".mov")):
                continue
            full = os.path.join(self._save_dir, fname)
            try:
                stat    = os.stat(full)
                mtime   = datetime.fromtimestamp(stat.st_mtime)
                age     = (datetime.now() - mtime).days
                entries.append({
                    "path":       full,
                    "filename":   fname,
                    "size_bytes": stat.st_size,
                    "size_str":   _size_str(full),
                    "mtime":      mtime.strftime("%Y-%m-%d %H:%M"),
                    "age_days":   age,
                })
            except OSError:
                continue
        return entries

    def print_recordings(self) -> None:
        """Print a Rich table of all saved recordings."""
        recordings = self.list_recordings()
        if not recordings:
            _print(f"[dim]No recordings found in {self._save_dir}[/dim]")
            return
        if _RICH and console:
            t = Table(
                box=box.SIMPLE_HEAVY,
                show_header=True,
                header_style="bold cyan",
                padding=(0, 1),
            )
            t.add_column("#",        style="bold yellow", width=4)
            t.add_column("Filename", style="white",       width=40)
            t.add_column("Size",     style="cyan",        width=10)
            t.add_column("Date",     style="dim",         width=18)
            t.add_column("Age",      style="dim",         width=10)
            for i, r in enumerate(recordings, 1):
                t.add_row(
                    str(i),
                    r["filename"],
                    r["size_str"],
                    r["mtime"],
                    f"{r['age_days']}d ago",
                )
            console.print(Panel(
                t,
                title=f"Recordings in {self._save_dir}",
                border_style="blue",
            ))
        else:
            for i, r in enumerate(recordings, 1):
                print(f"  {i:3}. {r['filename']:<40} {r['size_str']:<10} {r['mtime']}")

    def _cleanup_old_recordings(self, max_age_days: int) -> int:
        """
        Delete recordings older than max_age_days.
        Returns number of files deleted.
        FIX v1: recordings accumulated forever with no cleanup.
        """
        if max_age_days <= 0 or not os.path.isdir(self._save_dir):
            return 0
        cutoff = datetime.now() - timedelta(days=max_age_days)
        deleted = 0
        for entry in self.list_recordings():
            try:
                mtime = datetime.strptime(entry["mtime"], "%Y-%m-%d %H:%M")
                if mtime < cutoff:
                    os.remove(entry["path"])
                    # Also remove companion .log if present
                    log_path = entry["path"].replace(".mp4", "_ffmpeg.log") \
                                            .replace(".mov", "_ffmpeg.log")
                    if os.path.exists(log_path):
                        os.remove(log_path)
                    deleted += 1
                    _print(f"[dim]🗑  Deleted old recording: {entry['filename']}[/dim]")
            except (OSError, ValueError):
                continue
        return deleted

    # ══════════════════════════════════════════════════════════
    # CONTEXT MANAGER
    # ══════════════════════════════════════════════════════════

    def __enter__(self) -> "ScreenRecorder":
        """Context manager entry — returns self for use in 'with' block."""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        """
        Context manager exit — always stop recording.
        FIX v1: no context manager — stop() could be missed on exception.
        """
        if self.is_recording:
            self.stop()
        return False   # do not suppress exceptions

    def __repr__(self) -> str:
        state = "RECORDING" if self.is_recording else "stopped"
        return (
            f"ScreenRecorder("
            f"method={self._method!r}, "
            f"state={state!r}, "
            f"fps={self._fps}, "
            f"crf={self._crf}"
            f")"
        )


# ══════════════════════════════════════════════════════════════
# STANDALONE CLI
# ══════════════════════════════════════════════════════════════

def _cli() -> None:
    """
    Run screen_recorder.py directly for quick manual recording.

    Usage:
      python screen_recorder.py                  # interactive start/stop
      python screen_recorder.py --list           # list saved recordings
      python screen_recorder.py --status         # show recorder status
      python screen_recorder.py --cleanup 7      # delete recordings > 7 days
      python screen_recorder.py --duration 60    # record for 60 seconds then stop
    """
    import argparse
    parser = argparse.ArgumentParser(
        prog="screen_recorder.py",
        description="Screen recorder CLI",
    )
    parser.add_argument("--list",     action="store_true",
                        help="List saved recordings")
    parser.add_argument("--status",   action="store_true",
                        help="Show recorder status")
    parser.add_argument("--cleanup",  type=int, metavar="DAYS",
                        help="Delete recordings older than N days")
    parser.add_argument("--duration", type=int, metavar="SECS",
                        help="Record for N seconds then stop automatically")
    parser.add_argument("--fps",      type=int, default=15,
                        help="Frames per second (default 15)")
    parser.add_argument("--crf",      type=int, default=28,
                        help="Quality factor 0-51 (default 28)")
    parser.add_argument("--prefix",   type=str, default="ai_run",
                        help="Filename prefix (default: ai_run)")
    parser.add_argument("--save-dir", type=str, default="",
                        help="Output directory (default: ~/Desktop/ai-recordings)")
    args = parser.parse_args()

    rec = ScreenRecorder(
        save_dir = args.save_dir or None,
        fps      = args.fps,
        crf      = args.crf,
        prefix   = args.prefix,
    )

    if args.status:
        rec.print_status()
        return

    if args.list:
        rec.print_recordings()
        return

    if args.cleanup is not None:
        deleted = rec._cleanup_old_recordings(args.cleanup)
        _print(f"[green]Deleted {deleted} old recording(s)[/green]")
        return

    if not rec.available:
        _print(
            "[red]❌ No recording backend available.\n"
            "   Install ffmpeg: brew install ffmpeg (macOS) | "
            "apt install ffmpeg (Linux)[/red]"
        )
        sys.exit(1)

    if args.duration:
        # Timed recording
        _print(f"[cyan]Recording for {args.duration} seconds...[/cyan]")
        if rec.start():
            time.sleep(args.duration)
            path = rec.stop()
            if path:
                preview = rec.get_preview_cmd()
                if preview:
                    _print(f"[dim]Preview: {preview}[/dim]")
    else:
        # Interactive recording
        if rec.start():
            try:
                _print("[dim]Press [bold]CTRL+C[/bold] to stop recording...[/dim]")
                while rec.is_recording:
                    elapsed = rec.elapsed_str
                    sys.stdout.write(f"\r🎥 Recording: {elapsed}   ")
                    sys.stdout.flush()
                    time.sleep(1)
            except KeyboardInterrupt:
                print()
            finally:
                path = rec.stop()
                if path:
                    preview = rec.get_preview_cmd()
                    if preview:
                        _print(f"[dim]Preview: {preview}[/dim]")


if __name__ == "__main__":
    _cli()
