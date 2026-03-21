# ============================================================
# engines/strategy_engine/nodes/design_node.py — Design Node v4.0
#
# Changes from v3.0:
#   - Added UI UX Pro Max skill integration (_call_ui_skill)
#   - UI skill output injected into both ui_design_node prompts
#   - ClawVault: store_decision() on every successful design run
#   - design_system key added to return state (used by coder_node)
#   - All v3.0 logic preserved — skill is additive, not replacing
# ============================================================
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request

from engines.strategy_engine.nodes.router_node import release_agent_slot
from meta_orchestrator.persona_manager import select_department_persona

# ── Project root on sys.path ──────────────────────────────────
_NODE_DIR     = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.abspath(os.path.join(_NODE_DIR, "..", "..", ".."))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

# ── UI Skill path resolution ──────────────────────────────────
_SKILL_ROOT = os.path.join(_PROJECT_ROOT, "skills", "ui-ux-pro-max")

_SKILL_SEARCH_CANDIDATES = [
    # Primary UI design-system script (what we really want)
    os.path.join(_SKILL_ROOT, "cli", "assets", "scripts", "design_system.py"),
    # Other fallbacks (likely unused, but harmless)
    os.path.join(_SKILL_ROOT, ".claude", "skills", "design-system", "scripts", "search-slides.py"),
    os.path.join(_SKILL_ROOT, ".claude", "skills", "design", "scripts", "cip", "search.py"),
    os.path.join(_SKILL_ROOT, ".claude", "skills", "design", "scripts", "logo", "search.py"),
]

_SKILL_SCRIPT = next(
    (p for p in _SKILL_SEARCH_CANDIDATES if os.path.exists(p)), None
)

# ── FallbackPersona — defined BEFORE try/except ──────────────
class _FallbackPersona:
    system_prompt  = ""
    role_id        = "senior_ux"
    title          = "Senior UX/UI Designer"
    primary_skills = []


try:
    from model_manager import switch_for_agent
    from core.progress_display import NodeProgress
    from meta_orchestrator.state import BuildState, compute_error_hash
    from meta_orchestrator.personas import PERSONAS
except ImportError:
    PERSONAS = {}

    def switch_for_agent(r, **kw):
        pass

    class NodeProgress:
        def __init__(self, *a, **k): pass
        def start(self): pass
        def stop(self, *a): pass


try:
    from meta_orchestrator.state import BuildState, compute_error_hash
except ImportError:
    from meta_orchestrator.state import BuildState, compute_error_hash  # type: ignore

# ── ClawVault (optional — never crashes main pipeline) ────────
try:
    from memory.clawvault import store_decision, store_lesson, init_vault
    _VAULT_OK = True
except ImportError:
    _VAULT_OK = False
    def store_decision(*a, **k): pass
    def store_lesson(*a, **k): pass
    def init_vault(): pass


# ══════════════════════════════════════════════════════════════
# UI SKILL HELPER
# ══════════════════════════════════════════════════════════════

def _call_ui_skill(
    request:      str,
    project_path: str,
    domain:       str = "web",
    project_name: str = "project",
) -> str:
    """
    Call UI UX Pro Max skill search script as subprocess.
    Returns markdown design system string, or "" if skill unavailable.

    Never raises — always fails gracefully so LLM fallback kicks in.
    """
    if not _SKILL_SCRIPT:
        print(f"[design_node] UI skill script not found in {_SKILL_ROOT} — using LLM only")
        return ""

    # Map domain → stack flag supported by the skill
    cmd = [
        sys.executable,
        _SKILL_SCRIPT,
        request[:500],          # positional: query
        "--format", "markdown",
        "--project-name", project_name,
    ]


    # Add --persist only if project_path exists and is writable
    if project_path and os.path.isdir(project_path):
        cmd.append("--persist")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,          # BM25 is deterministic — must be fast
            cwd=project_path or _SKILL_ROOT,
        )
        output = result.stdout.strip()
        if result.returncode != 0:
            print(f"[design_node] UI skill exited {result.returncode}: {result.stderr[:200]}")
            return ""
        if not output:
            print("[design_node] UI skill returned empty output — using LLM only")
            return ""
        print(f"[design_node] ✅ UI skill: {len(output)} chars of design context injected")
        return output
    except subprocess.TimeoutExpired:
        print("[design_node] UI skill timed out (>30s) — using LLM only")
        return ""
    except Exception as e:
        print(f"[design_node] UI skill error: {e} — using LLM only")
        return ""


# ══════════════════════════════════════════════════════════════
# LLM HELPERS  (unchanged from v3.0)
# ══════════════════════════════════════════════════════════════

def _safe_truncate(text: str, limit: int = 12_000) -> str:
    if len(text) <= limit:
        return text
    return text[:max(limit - 200, 0)] + "\n\n...[PROMPT TRUNCATED IN DESIGN NODE]..."


def _get_design_model() -> str:
    from core.config import AgentConfig
    cfg = AgentConfig.from_profile("planner")
    return cfg.model_name


def _call_lm_studio_chat(
    model:       str,
    prompt:      str,
    system:      str  = "",
    temperature: float = 0.4,
    max_tokens:  int   = 2048,
    timeout:     int   = 600,
) -> dict:
    base = (os.getenv("LM_STUDIO_BASE_URL") or "http://localhost:1234/v1").rstrip("/")
    url  = f"{base}/chat/completions"
    prompt = _safe_truncate(prompt)

    messages: list[dict] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": model, "messages": messages,
        "temperature": temperature, "max_tokens": max_tokens,
    }
    data = json.dumps(payload).encode("utf-8")
    req  = urllib.request.Request(
        url, data=data, method="POST",
        headers={
            "Content-Type":  "application/json",
            "Authorization": "Bearer lm-studio",
        },
    )

    start_time = time.time()
    print(f" ⏳ LM Studio design ({model}) — timeout {timeout}s ...")

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            response_data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"LM Studio HTTP {e.code}: {e.read().decode()[:500]}")
    except (urllib.error.URLError, socket.timeout) as e:
        raise RuntimeError(f"LM Studio timed out or connection failed after {timeout}s: {e}")
    except json.JSONDecodeError as e:
        raise RuntimeError(f"LM Studio returned invalid JSON: {e}")

    elapsed = time.time() - start_time
    content = response_data.get("choices", [{}])[0].get("message", {}).get("content", "") or ""
    usage   = response_data.get("usage", {}) or {}
    print(f" ✅ LM Studio (design) finished in {elapsed:.1f}s")

    return {
        "content":           content.strip(),
        "duration":          elapsed,
        "prompt_tokens":     usage.get("prompt_tokens", 0),
        "completion_tokens": usage.get("completion_tokens", 0),
        "raw":               response_data,
    }


# ══════════════════════════════════════════════════════════════
# DESIGN PROMPT TEMPLATES  (v4.0 — UI skill context injected)
# ══════════════════════════════════════════════════════════════

def build_ux_prompt(request: str, state: BuildState) -> str:
    persona = PERSONAS.get("senior_ux") or _FallbackPersona()
    return f"""{persona.system_prompt}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
UX DESIGN ENGAGEMENT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

REQUEST: {request}

DELIVERABLES (produce ALL):

1. USER RESEARCH SUMMARY
   - Target user personas (2-3)
   - User needs and pain points
   - Key user scenarios

2. INFORMATION ARCHITECTURE
   - Site/app structure
   - Navigation hierarchy
   - Content organization

3. USER JOURNEY MAP
   - Key user flows
   - Touchpoints and emotions
   - Opportunities for improvement

4. WIREFRAMES (text description)
   - Key screens/pages
   - Layout and structure
   - Interactive elements

5. USABILITY CONSIDERATIONS
   - Accessibility requirements
   - Responsive considerations
   - Error handling patterns

6. DESIGN RECOMMENDATIONS
   - Priority features for MVP
   - Success metrics
   - Next steps for UI design

PROJECT CONTEXT:
- Framework: {state.get('framework', 'N/A')}
- Platform: {state.get('project_type', 'Web')}

OUTPUT FORMAT: Markdown with clear section headers.
⛔ FORBIDDEN: Placeholder text, incomplete sections, vague descriptions.
✅ DONE WHEN: All 6 sections complete with actionable design guidance.
"""


def build_ui_prompt(
    request:       str,
    state:         BuildState,
    skill_context: str = "",       # ← NEW: UI skill design system
) -> str:
    persona = PERSONAS.get("senior_ui") or _FallbackPersona()

    # Inject skill context block if available
    skill_block = ""
    if skill_context:
        skill_block = f"""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
DESIGN INTELLIGENCE (from UI UX Pro Max Skill)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{skill_context[:3000]}

USE the above recommended patterns, palette, and typography as your
foundation. Extend and specialise for this specific project below.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

    return f"""{persona.system_prompt}
{skill_block}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
UI DESIGN ENGAGEMENT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

REQUEST: {request}

DELIVERABLES (produce ALL):

1. DESIGN SYSTEM FOUNDATION
   - Color palette (primary, secondary, semantic colors)
   - Typography scale
   - Spacing system
   - Border radius and shadows

2. COMPONENT SPECIFICATIONS
   - Button variants (primary, secondary, ghost, etc.)
   - Form elements (inputs, selects, checkboxes)
   - Navigation components
   - Card and container styles

3. LAYOUT PATTERNS
   - Grid system
   - Responsive breakpoints
   - Common page layouts

4. VISUAL HIERARCHY
   - Heading styles
   - Text styles
   - Icon usage guidelines

5. INTERACTION STATES
   - Hover, focus, active states
   - Loading states
   - Error states

6. ACCESSIBILITY GUIDELINES
   - Color contrast requirements
   - Focus indicators
   - Screen reader considerations

PROJECT CONTEXT:
- Framework: {state.get('framework', 'N/A')}
- Existing UX: Review for consistency

OUTPUT FORMAT: Markdown with design specifications.
Include CSS/Tailwind classes where applicable.
⛔ FORBIDDEN: Placeholder text, incomplete specs.
✅ DONE WHEN: All 6 sections with specific, implementable values.
"""


# ══════════════════════════════════════════════════════════════
# MAIN NODE FUNCTIONS
# ══════════════════════════════════════════════════════════════

def design_node(state: BuildState) -> dict:
    from core.model_manager import release_agent_slot
    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "designer"

    try:
        # Department persona for design (applications_engineering)
        persona = select_department_persona(state, department="applications_engineering")

        request     = state.get("request", "").lower()
        ui_keywords = ["visual", "ui design", "color", "typography", "style", "theme", "design system"]
        ux_keywords = ["ux", "user experience", "research", "wireframe", "journey", "persona"]
        is_ui = any(kw in request for kw in ui_keywords)
        is_ux = any(kw in request for kw in ux_keywords)

        if is_ui and not is_ux:
            result = ui_design_node(state)
        else:
            result = ux_design_node(state)

        # Attach persona info to result
        result.setdefault("current_agent", persona.role_id)
        result.setdefault("current_department", persona.department)

        try:
            from meta_orchestrator.memory.agents import record_task_outcome
            _succeeded = "error" not in str(result.get("errors", [])).lower()
            record_task_outcome(agent_name, success=_succeeded)
        except Exception:
            pass

        return result
    finally:
        release_agent_slot(agent_name)


def ux_design_node(state: BuildState) -> dict:
    """UX Design node — research, wireframes, user journeys."""
    switch_for_agent("planner")
    init_vault()

    prog         = NodeProgress("senior_ux", "design")
    project_path = state.get("output_dir") or state.get("project_path", "")
    request      = state.get("request", "")
    iteration    = int(state.get("iteration", 0))
    run_id       = state.get("run_id", "")

    prog.start()

    try:
        model  = _get_design_model()
        prompt = build_ux_prompt(request, state)

        try:
            resp    = _call_lm_studio_chat(
                model=model, prompt=prompt, system="",
                temperature=0.4, max_tokens=2048,
                timeout=int(os.getenv("DESIGN_LLM_TIMEOUT", "600")),
            )
            content = resp["content"]
        except Exception as e:
            raise RuntimeError(f"LLM call failed in ux_design_node: {e}")

        files_written: list[str] = []
        output_files = [
            ("ux_research.md", content),
            (
                "wireframes.md",
                "# Wireframe Descriptions\n\n"
                + content.split("4. WIREFRAMES")[1].split("5.")[0]
                if "4. WIREFRAMES" in content else "",
            ),
        ]
        for filename, file_content in output_files:
            if file_content:
                filepath = os.path.join(project_path, filename)
                try:
                    os.makedirs(
                        os.path.dirname(filepath) if os.path.dirname(filepath) else project_path,
                        exist_ok=True,
                    )
                    with open(filepath, "w", encoding="utf-8") as f:
                        f.write(file_content.strip())
                    files_written.append(filepath)
                except Exception as we:
                    print(f"[WARN] Could not write {filename}: {we}")

        # ClawVault
        store_decision(
            title=f"UX Design — {state.get('domain', 'web')}",
            context=request[:300],
            decision=content[:500],
            run_id=run_id,
            agent="ux_design_node",
        )

        prog.stop("✅ UX design completed", "green")

        return {
            "ux_output":     content[:4000],
            "design_output": content[:4000],
            "design_system": "",               # UX node has no design system
            "files_written": state.get("files_written", []) + files_written,
            "current_agent": "senior_ux",
            "iteration":     iteration,
        }

    except Exception as e:
        error_msg = str(e)
        traceback.print_exc()
        prog.stop(f"❌ UX design failed: {error_msg}", "red")
        store_lesson(
            agent="ux_design_node",
            domain=state.get("domain", "web"),
            lesson=f"FAILURE: {error_msg}",
            run_id=state.get("run_id", ""),
            tags=["ux", "failure"],
        )
        return {
            "ux_output":     f"Error: {error_msg}",
            "design_system": "",
            "errors":        [error_msg],
            "current_agent": "senior_ux",
        }


def ui_design_node(state: BuildState) -> dict:
    """UI Design node — visual design, design systems + UI skill context."""
    switch_for_agent("planner")
    init_vault()

    prog         = NodeProgress("senior_ui", "design")
    project_path = state.get("output_dir") or state.get("project_path", "")
    request      = state.get("request", "")
    iteration    = int(state.get("iteration", 0))
    run_id       = state.get("run_id", "")
    domain       = state.get("domain", "web")
    project_name = state.get("project_name", "project")

    prog.start()

    # ── Step 1: Call UI skill (fast, deterministic, BM25) ────
    skill_context = _call_ui_skill(
        request=request,
        project_path=project_path,
        domain=domain,
        project_name=project_name,
    )

    try:
        model  = _get_design_model()
        # ── Step 2: Inject skill context into LLM prompt ─────
        prompt = build_ui_prompt(request, state, skill_context=skill_context)

        try:
            resp    = _call_lm_studio_chat(
                model=model, prompt=prompt, system="",
                temperature=0.4, max_tokens=2048,
                timeout=int(os.getenv("DESIGN_LLM_TIMEOUT", "600")),
            )
            content = resp["content"]
        except Exception as e:
            raise RuntimeError(f"LLM call failed in ui_design_node: {e}")

        # ── Step 3: Combine skill + LLM into final design_system
        design_system = (
            f"## Design Intelligence (UI Skill)\n{skill_context}\n\n"
            f"## Full Design System (LLM)\n{content}"
            if skill_context
            else content
        )

        files_written: list[str] = []
        output_files = [
            ("design_system.md", design_system),
            (
                "component_specs.md",
                "# Component Specifications\n\n"
                + content.split("2. COMPONENT")[1].split("3.")[0]
                if "2. COMPONENT" in content else "",
            ),
        ]
        if skill_context:
            output_files.append(("ui_skill_context.md", skill_context))

        for filename, file_content in output_files:
            if file_content:
                filepath = os.path.join(project_path, filename)
                try:
                    os.makedirs(
                        os.path.dirname(filepath) if os.path.dirname(filepath) else project_path,
                        exist_ok=True,
                    )
                    with open(filepath, "w", encoding="utf-8") as f:
                        f.write(file_content.strip())
                    files_written.append(filepath)
                except Exception as we:
                    print(f"[WARN] Could not write {filename}: {we}")

        # ── Step 4: ClawVault decision ────────────────────────
        store_decision(
            title=f"UI Design System — {domain}",
            context=request[:300],
            decision=design_system[:600],
            run_id=run_id,
            agent="ui_design_node",
        )

        prog.stop("✅ UI design completed", "green")

        return {
            "ui_output":     content[:4000],
            "design_output": design_system[:4000],
            "design_system": design_system,    # ← injected into coder_node
            "files_written": state.get("files_written", []) + files_written,
            "current_agent": "senior_ui",
            "iteration":     iteration,
        }

    except Exception as e:
        error_msg = str(e)
        traceback.print_exc()
        prog.stop(f"❌ UI design failed: {error_msg}", "red")
        store_lesson(
            agent="ui_design_node",
            domain=domain,
            lesson=f"FAILURE: {error_msg}",
            run_id=run_id,
            tags=["ui", "failure"],
        )
        return {
            "ui_output":     f"Error: {error_msg}",
            "design_system": skill_context,    # still pass skill context even on LLM fail
            "errors":        [error_msg],
            "current_agent": "senior_ui",
        }


__all__ = [
    "design_node",
    "ux_design_node",
    "ui_design_node",
    "build_ux_prompt",
    "build_ui_prompt",
]
