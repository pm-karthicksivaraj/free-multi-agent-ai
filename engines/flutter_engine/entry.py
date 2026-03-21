# ============================================================
# engines/flutter_engine/entry.py — v3
#
# Changes from v2:
# 1. _scaffold_flutter_project() added as Step 1 — runs
#    "flutter create <slug>" BEFORE crew or preflight touches
#    anything. Ensures lib/, android/, ios/, test/ all exist.
# 2. _create_l10n_arb_files() added as Step 2 — pre-creates
#    lib/l10n/app_en.arb + app_vi.arb stubs so pubspec
#    generate:true / flutter gen-l10n never crashes on
#    missing directory.
# 3. _postflight_flutter() added as Step 6 — runs
#    flutter pub get + flutter analyze AFTER crew finishes
#    writing all files. Replaces the crew doing it internally.
# 4. Scaffold failure is fatal (returns early).
#    l10n stub creation is non-fatal (logs and continues).
#    Postflight errors are captured in result["errors"] and
#    set done=False so main.py shows ⚠️ Incomplete correctly.
# 5. All three new steps have _progress() spinners and
#    _log() audit entries.
# 6. All v2 fixes retained unchanged:
#    - run_flutter_crew() arg order fixed
#    - eject_after_agent("debugger") not "debug"
#    - pubspec_validator preflight still runs as Step 3
#    - try/except around crew + strategy engine
# ============================================================
from __future__ import annotations

import os
import time
import traceback
import subprocess
from rich.console import Console

console = Console()

# ── model_manager lives at ROOT — never inside core/ ─────────
try:
    from model_manager import switch_for_agent, eject_after_agent
    MODEL_MANAGER_OK = True
except ImportError:
    MODEL_MANAGER_OK = False
    def switch_for_agent(role: str) -> None: pass   # noqa: E731
    def eject_after_agent(role: str) -> None: pass  # noqa: E731


# ── Helpers ───────────────────────────────────────────────────

def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass


def _progress(*labels):
    try:
        from core.progress_display import NodeProgress
        return NodeProgress(*labels)
    except Exception:
        class _Dummy:
            def __enter__(self): return self
            def __exit__(self, *_): pass
        return _Dummy()


# ══════════════════════════════════════════════════════════════
# STEP 1 — Flutter scaffold
# ══════════════════════════════════════════════════════════════

def _scaffold_flutter_project(output_dir: str) -> bool:
    """
    Run 'flutter create <slug>' inside the parent directory
    BEFORE the crew or preflight writes any files.

    This ensures the full Flutter project structure exists:
    lib/, android/, ios/, test/, analysis_options.yaml,
    pubspec.yaml skeleton, and AndroidManifest.xml.

    Skipped if pubspec.yaml already exists (resume-safe).
    Fatal on failure — crew cannot run without a scaffold.
    """
    parent_dir = os.path.dirname(output_dir)
    slug = os.path.basename(output_dir)
    pubspec_path = os.path.join(output_dir, "pubspec.yaml")

    if os.path.exists(pubspec_path):
        console.print("  → Scaffold already exists — skipping flutter create")
        _log("scaffold: skipped (pubspec.yaml exists)")
        return True

    os.makedirs(parent_dir, exist_ok=True)
    console.print(f"  → Running: flutter create {slug}")
    _log(f"scaffold: flutter create {slug} in {parent_dir}")

    try:
        result = subprocess.run(
            ["flutter", "create", "--org", "com.example", slug],
            cwd=parent_dir,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        console.print("  ❌ flutter create timed out after 120s")
        _log("scaffold: TIMEOUT flutter create")
        return False
    except FileNotFoundError:
        console.print("  ❌ flutter not found — is Flutter SDK installed and in PATH?")
        _log("scaffold: flutter binary not found")
        return False

    if result.returncode != 0:
        console.print(f"  ❌ flutter create failed:\n{result.stderr[:500]}")
        _log(f"scaffold: FAILED returncode={result.returncode} stderr={result.stderr[:300]}")
        return False

    console.print("  ✅ flutter create succeeded")
    _log(f"scaffold: OK — project created at {output_dir}")
    return True


# ══════════════════════════════════════════════════════════════
# STEP 2 — l10n ARB stubs
# ══════════════════════════════════════════════════════════════

def _create_l10n_arb_files(output_dir: str) -> None:
    """
    Pre-create lib/l10n/app_en.arb and app_vi.arb stubs so
    'flutter gen-l10n' never crashes on a missing directory.

    The crew's Flutter Developer agent will overwrite these
    with the real localisation keys — these are just seeds
    to unblock the preflight and gen-l10n steps.

    Non-fatal: logs and continues even if write fails.
    """
    l10n_dir = os.path.join(output_dir, "lib", "l10n")

    try:
        os.makedirs(l10n_dir, exist_ok=True)

        en_arb = os.path.join(l10n_dir, "app_en.arb")
        vi_arb = os.path.join(l10n_dir, "app_vi.arb")

        base_en = '{\n  "@@locale": "en",\n  "appTitle": "App"\n}\n'
        base_vi = '{\n  "@@locale": "vi",\n  "appTitle": "\u1ee8ng d\u1ee5ng"\n}\n'

        if not os.path.exists(en_arb):
            with open(en_arb, "w", encoding="utf-8") as f:
                f.write(base_en)

        if not os.path.exists(vi_arb):
            with open(vi_arb, "w", encoding="utf-8") as f:
                f.write(base_vi)

        console.print("  ✅ l10n ARB stubs created (crew will overwrite with real keys)")
        _log("l10n_stubs: OK")

    except Exception as e:
        console.print(f"  ⚠️  l10n stub creation failed (non-fatal): {e}")
        _log(f"l10n_stubs: EXCEPTION {e}")


# ══════════════════════════════════════════════════════════════
# STEP 6 — Postflight
# ══════════════════════════════════════════════════════════════

def _postflight_flutter(output_dir: str) -> dict:
    """
    Run 'flutter pub get' and 'flutter analyze' AFTER the crew
    has finished writing all files.

    This replaces the crew doing pub get internally — the crew
    focuses on writing correct code; entry.py owns the build
    verification lifecycle.

    Returns:
        {"done": bool, "errors": list[str]}
    """
    errors = []

    # ── flutter pub get ───────────────────────────────────────
    console.print("  → Running: flutter pub get")
    _log("postflight: flutter pub get")

    try:
        r = subprocess.run(
            ["flutter", "pub", "get"],
            cwd=output_dir,
            capture_output=True,
            text=True,
            timeout=180,
        )
        combined = r.stdout + r.stderr
        if r.returncode != 0 and "Got dependencies" not in combined:
            errors.append(f"flutter pub get failed: {r.stderr[:300]}")
            console.print("  ❌ flutter pub get failed")
            _log(f"postflight: pub get FAILED\n{r.stderr[:300]}")
        else:
            console.print("  ✅ flutter pub get succeeded")
            _log("postflight: pub get OK")
    except subprocess.TimeoutExpired:
        errors.append("flutter pub get timed out after 180s")
        console.print("  ❌ flutter pub get timed out")
        _log("postflight: pub get TIMEOUT")
    except Exception as e:
        errors.append(f"flutter pub get exception: {e}")
        _log(f"postflight: pub get EXCEPTION {e}")

    # ── flutter analyze ───────────────────────────────────────
    console.print("  → Running: flutter analyze")
    _log("postflight: flutter analyze")

    try:
        r = subprocess.run(
            ["flutter", "analyze"],
            cwd=output_dir,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if r.returncode != 0:
            errors.append(f"flutter analyze issues: {r.stdout[:300]}")
            console.print("  ⚠️  flutter analyze found issues (see errors)")
            _log(f"postflight: analyze ISSUES\n{r.stdout[:300]}")
        else:
            console.print("  ✅ flutter analyze clean")
            _log("postflight: analyze CLEAN")
    except subprocess.TimeoutExpired:
        errors.append("flutter analyze timed out after 120s")
        console.print("  ⚠️  flutter analyze timed out (non-fatal)")
        _log("postflight: analyze TIMEOUT")
    except Exception as e:
        errors.append(f"flutter analyze exception: {e}")
        _log(f"postflight: analyze EXCEPTION {e}")

    return {"done": len(errors) == 0, "errors": errors}


# ══════════════════════════════════════════════════════════════
# DEFAULT RESULT SKELETON
# ══════════════════════════════════════════════════════════════

def _empty_result(engine: str = "crewai_turbo") -> dict:
    return {
        "done":             False,
        "engine":           engine,
        "quality_score":    0,
        "review_notes":     "",
        "marketing_output": "",
        "doc_output":       "",
        "files_written":    [],
        "build_status":     "failed",
        "errors":           [],
        "iteration":        0,
        "elapsed_secs":     0.0,
        "pipeline":         "",
        "package_name":     "",
        "output_dir":       "",
    }


# ══════════════════════════════════════════════════════════════
# MAIN ENTRY POINT
# ══════════════════════════════════════════════════════════════

def run_flutter_engine(
    request: str,
    mode: str,
    complexity: str,
    pipeline: str,
    output_dir: str,
    profile: object,
    extra_state: dict | None = None,
    run_id: str | None = None,
) -> dict:
    """
    Flutter Engine entry point — called by main.py router.

    Execution order
    ---------------
    1. _scaffold_flutter_project()  — flutter create (fatal if fails)
    2. _create_l10n_arb_files()     — ARB stubs (non-fatal)
    3. pubspec_validator preflight  — pub get / gen-l10n (non-fatal)
    4. switch_for_agent("coder")    — load coder LLM
    5. run_flutter_crew()           — architect + planner + developer
    6. _postflight_flutter()        — pub get + analyze (sets done)
    7. eject_after_agent()          — unload LLM
    8. run_strategy_engine()        — post-build docs (non-fatal)
    """
    extra_state = extra_state or {}

    # however you previously built the initial state:
    state = {
        "request": request,
        "mode": mode,
        "output_dir": output_dir,
        "profile": profile,
        "pipeline": pipeline,
        "run_id": run_id,
        **extra_state,   # merge from main
    }
    start  = time.time()
    result = _empty_result()
    result["pipeline"]   = pipeline
    result["output_dir"] = output_dir

    fw    = profile.framework      if profile else "Flutter"
    zero  = profile.zero_condition if profile else "ZERO errors"
    label = getattr(profile, "label", output_dir)

    console.rule(f"[bold cyan]Flutter Engine — {fw}[/bold cyan]")
    console.print(f"  Project:    {label}")
    console.print(f"  Mode:       {mode}")
    console.print(f"  Complexity: {complexity}")
    console.print(f"  Pipeline:   {pipeline}")
    console.print(f"  Target:     {zero}")

    _log(
        f"flutter_engine START | mode={mode} complexity={complexity} "
        f"pipeline={pipeline} dir={output_dir}"
    )

    # ── Step 1: Flutter scaffold ──────────────────────────────
    with _progress("scaffold"):
        scaffolded = _scaffold_flutter_project(output_dir)

    if not scaffolded:
        result["errors"]       = ["flutter create failed — cannot proceed without scaffold"]
        result["build_status"] = "scaffold_failed"
        result["elapsed_secs"] = time.time() - start
        _log("flutter_engine ABORT — scaffold failed")
        return result

    # ── Step 2: l10n ARB stubs ────────────────────────────────
    with _progress("l10n_stubs"):
        _create_l10n_arb_files(output_dir)

    # ── Step 3: Preflight (pubspec_validator) ─────────────────
    try:
        with _progress("preflight"):
            from engines.flutter_engine.pubspec_validator import full_preflight
            required = getattr(profile, "required_files", None) or []
            pf = full_preflight(output_dir, required_files=required)

            for entry in pf.log:
                console.print(f"  [dim]{entry}[/dim]")

            if pf.errors:
                for err in pf.errors:
                    console.print(f"  [yellow]⚠️  preflight: {err}[/yellow]")

            if not pf.ok:
                has_pubget_error = any(
                    "pub get failed" in e.lower() for e in pf.errors
                )
                if has_pubget_error:
                    console.print("[red]❌ Preflight: flutter pub get failed — aborting.[/red]")
                    result["errors"]       = pf.errors
                    result["build_status"] = "preflight_failed"
                    result["elapsed_secs"] = time.time() - start
                    _log(f"flutter_engine ABORT — preflight failed: {pf.errors}")
                    return result

                console.print("[yellow]⚠️  Preflight incomplete (non-fatal) — continuing.[/yellow]")
            else:
                console.print("  [green]✅ Preflight OK[/green]")
                _log(
                    f"preflight OK | fixed_pubspec={pf.pubspec_fixed} "
                    f"fixed_l10n={pf.l10n_fixed}"
                )

    except Exception as e:
        console.print(f"  [yellow]⚠️  Preflight exception (continuing): {e}[/yellow]")
        _log(f"preflight EXCEPTION: {e}")

    # ── Step 4: Load coder model ──────────────────────────────
    with _progress("model_loader"):
        switch_for_agent("coder")

    # ── Step 5: Run CrewAI build ──────────────────────────────
    build: dict = {}
    try:
        with _progress("crew_build"):
            from engines.flutter_engine.crew import run_flutter_crew
            build = run_flutter_crew(
                request    = request,
                complexity = complexity,
                output_dir = output_dir,
                profile    = profile,
                mode       = mode,
            )
    except Exception as e:
        tb = traceback.format_exc()
        console.print(f"[red]❌ Crew exception: {e}[/red]")
        _log(f"flutter_engine crew EXCEPTION:\n{tb}")
        result["errors"]       = [str(e)]
        result["build_status"] = "crew_failed"
        result["elapsed_secs"] = time.time() - start
        return result

    # Merge crew result — pipeline key is always ours
    result.update(build)
    result["pipeline"] = pipeline

    # ── Step 6: Postflight — pub get + analyze ────────────────
    # Runs regardless of crew done status so we always know
    # the true build state from flutter's own toolchain.
    with _progress("postflight"):
        post = _postflight_flutter(output_dir)

    if not post["done"]:
        result["done"]         = False
        result["build_status"] = "postflight_failed"
        # Merge postflight errors with any crew errors
        existing_errors = result.get("errors") or []
        result["errors"] = existing_errors + post["errors"]
    else:
        # Only mark done if both crew AND postflight passed
        result["done"]         = bool(build.get("done", False))
        result["build_status"] = "clean" if result["done"] else "crew_incomplete"

    _log(
        f"postflight | done={post['done']} "
        f"errors={post['errors']}"
    )

    # ── Step 7: Eject models ──────────────────────────────────
    with _progress("model_eject"):
        eject_after_agent("coder")
        eject_after_agent("debugger")

    _log(
        f"crew finished | done={result.get('done')} "
        f"score={result.get('quality_score')} "
        f"files={len(result.get('files_written', []))}"
    )

    # ── Step 8: Post-build strategy engine ───────────────────
    # Only runs when build is fully clean and mode is new/feature.
    if result.get("done") and mode not in ("debug", "fix"):
        console.rule("[bold green]Post-Build (LangGraph)[/bold green]")
        try:
            with _progress("strategy_post_build"):
                from engines.strategy_engine.entry import run_strategy_engine
                post_strategy = run_strategy_engine(
                    request    = request,
                    mode       = mode,
                    output_dir = output_dir,
                    profile    = profile,
                    pipeline   = "langgraph_post_build",
                )

            result["marketing_output"] = post_strategy.get("marketing_output", "")
            result["doc_output"]       = post_strategy.get("doc_output", "")

            post_score = post_strategy.get("quality_score", 0)
            if post_score > result.get("quality_score", 0):
                result["quality_score"] = post_score
                result["review_notes"]  = post_strategy.get("review_notes", "")

            _log(f"post-build OK | post_score={post_score}")

        except Exception as e:
            tb = traceback.format_exc()
            console.print(f"[yellow]⚠️  Post-build exception (non-fatal): {e}[/yellow]")
            _log(f"flutter_engine post-build EXCEPTION:\n{tb}")
    else:
        if not result.get("done"):
            console.print("[yellow]⚠️  Build not clean — skipping post-build.[/yellow]")

    # ── Final timing + return ─────────────────────────────────
    result["elapsed_secs"] = time.time() - start
    result["engine"]       = "crewai_turbo"

    status_icon = "✅" if result.get("done") else "❌"
    console.print(
        f"\n{status_icon} Flutter Engine done | "
        f"score={result.get('quality_score')}/10 | "
        f"files={len(result.get('files_written', []))} | "
        f"elapsed={result['elapsed_secs']:.1f}s"
    )
    _log(
        f"flutter_engine END | done={result.get('done')} "
        f"elapsed={result['elapsed_secs']:.1f}s"
    )
    return result
