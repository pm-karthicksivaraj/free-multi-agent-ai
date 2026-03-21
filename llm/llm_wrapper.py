# ============================================================
# llm_wrapper.py — STABILITY HARDENED v7
# Changes from v6:
# 1. Import from AGENT_LLMS map — no individual imports
# 2. <think>...</think> stripper — DeepSeek R1 lesson
# 3. Action Input JSON validator — catches bad JSON before CrewAI parser
# 4. httpx global timeout patch — must run at import time
# 5. safe_llm_call uses retries=3 (was 2)
# 6. get_llm_for_role now uses AGENT_LLMS dict from llm_config
# ============================================================
from __future__ import annotations

import re
import json
import time
import httpx

from llm_config import AGENT_LLMS, local_coder


# ── Patch httpx timeouts globally ────────────────────────────
# Must happen at import time before any LLM call is made.
# Prevents silent hangs on large code generations (600s window).
_ORIG_CLIENT       = httpx.Client.__init__
_ORIG_ASYNC_CLIENT = httpx.AsyncClient.__init__

def _patched_client(self, **kwargs):
    kwargs.setdefault("timeout", httpx.Timeout(
        connect=30.0, read=600.0, write=60.0, pool=30.0
    ))
    _ORIG_CLIENT(self, **kwargs)

def _patched_async_client(self, **kwargs):
    kwargs.setdefault("timeout", httpx.Timeout(
        connect=30.0, read=600.0, write=60.0, pool=30.0
    ))
    _ORIG_ASYNC_CLIENT(self, **kwargs)

httpx.Client.__init__      = _patched_client
httpx.AsyncClient.__init__ = _patched_async_client


# ── Role → LLM ───────────────────────────────────────────────

def get_llm_for_role(role: str):
    """
    Return the local LLM object for a given agent role.
    Uses AGENT_LLMS from llm_config as single source of truth.
    No cloud fallback — fully local.
    """
    llm = AGENT_LLMS.get(role)
    if llm is None:
        print(f"  ⚠️  Unknown role '{role}' → falling back to local_coder")
        return local_coder
    return llm


# ── Guard 1: Strip <think> blocks ────────────────────────────

def strip_think_blocks(text: str) -> str:
    """
    Remove <think>...</think> blocks from DeepSeek R1 outputs.
    R1 reasoning blocks can be 800–2000 tokens.
    If not stripped, the ReAct parser sees garbage before Action:.
    """
    stripped = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    return stripped.strip()


# ── Guard 2: Validate LLM response not empty ─────────────────

def validate_llm_response(response, role: str = "") -> str:
    """
    Raise immediately if the LLM returned None, empty, or a blank string.
    Ensures CrewAI gets a clean exception, not a silent None.
    """
    if response is None:
        raise ValueError(
            f"[{role}] LLM returned None — "
            f"model may have crashed or context is overflowed"
        )

    # Unwrap CrewAI LLM response object
    if hasattr(response, "choices"):
        if not response.choices:
            raise ValueError(f"[{role}] LLM returned empty choices list")
        content = response.choices[0].message.content
    elif isinstance(response, str):
        content = response
    else:
        content = str(response)

    if not content or not content.strip():
        raise ValueError(
            f"[{role}] LLM returned empty string — "
            f"context overflow or model unloaded"
        )

    return content.strip()


# ── Guard 3: Validate tool call format ───────────────────────

def sanitize_tool_response(text: str, role: str = "") -> str:
    """
    Validate that CrewAI ReAct format is intact:
      Thought: ...
      Action: <tool_name>
      Action Input: {"key": "value"}

    Raises on:
    - Action: present but Action Input: missing
    - Multiple Action: lines (model tried multiple tools at once)
    - Action Input: is not valid JSON
    """
    if "Action:" in text and "Action Input:" not in text:
        raise ValueError(
            f"[{role}] Malformed tool call — "
            f"'Action:' found but 'Action Input:' missing.\n"
            f"Model output:\n{text[:300]}"
        )

    action_count = text.count("Action:")
    if action_count > 1:
        raise ValueError(
            f"[{role}] Multiple Action: lines ({action_count}) — "
            f"model tried to call multiple tools at once.\n"
            f"Model output:\n{text[:300]}"
        )

    # Validate Action Input JSON if present
    if "Action Input:" in text:
        match = re.search(r"Action Input:\s*(\{.*?\})", text, re.DOTALL)
        if match:
            raw_json = match.group(1).strip()
            try:
                json.loads(raw_json)
            except json.JSONDecodeError as e:
                raise ValueError(
                    f"[{role}] Action Input is not valid JSON: {e}\n"
                    f"Raw JSON: {raw_json[:200]}"
                )
        else:
            # Action Input line exists but no JSON object found
            raise ValueError(
                f"[{role}] Action Input: line found but no JSON object "
                f"matched — model output:\n{text[:300]}"
            )

    return text


# ── Guard 4: Full safe call with retries ─────────────────────

def safe_llm_call(
    llm,
    messages: list,
    role: str = "",
    retries: int = 3,           # was 2 — bumped to 3
    timeout: int = 120,
) -> str:
    """
    Retry wrapper around a raw LLM call.

    Pipeline:
      call LLM → validate not empty → strip <think> → validate tool format
    Retries on any ValueError or Exception up to `retries` attempts.
    Raises RuntimeError after all retries exhausted.
    """
    last_error: Exception | None = None

    for attempt in range(1, retries + 1):
        try:
            print(f"  🤖 [{role}] LLM call {attempt}/{retries}...")

            response = llm.call(messages=messages, timeout=timeout)

            # Step 1: not empty
            content = validate_llm_response(response, role)

            # Step 2: strip <think> blocks (DeepSeek R1)
            content = strip_think_blocks(content)

            # Step 3: validate tool call format
            content = sanitize_tool_response(content, role)

            print(f"  ✅ [{role}] Response OK ({len(content)} chars)")
            return content

        except ValueError as e:
            last_error = e
            print(f"  ⚠️  [{role}] Attempt {attempt} failed: {e}")
            if attempt < retries:
                wait = attempt * 3
                print(f"  ⏳ Waiting {wait}s before retry...")
                time.sleep(wait)

        except Exception as e:
            last_error = e
            print(f"  ❌ [{role}] Unexpected error: {e}")
            if attempt < retries:
                time.sleep(attempt * 3)

    raise RuntimeError(
        f"[{role}] LLM failed after {retries} attempts. "
        f"Last error: {last_error}"
    )
