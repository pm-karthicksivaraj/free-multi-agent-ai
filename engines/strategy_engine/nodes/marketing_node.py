# ============================================================
# engines/strategy_engine/nodes/marketing_node.py — v3 "AI CONTENT SYSTEM"
# Full multi-platform AI content engine:
#   Platform coverage : X, YouTube, Instagram, LinkedIn, TikTok
#   Per-platform      : System Instructions, Input Template,
#                       Content Engine Loop, Output Formats,
#                       Hook Styles, Structure Formats,
#                       Refinement Controls, CTA Rules,
#                       Prohibited Outputs, Command Menu
# ============================================================
from __future__ import annotations


import os
import sys
import traceback
from datetime import date

from engines.strategy_engine.nodes.router_node import release_agent_slot


# ── Project root on sys.path ──────────────────────────────────
_NODE_DIR     = os.path.dirname(os.path.abspath(__file__))
_ENGINE_DIR   = os.path.abspath(os.path.join(_NODE_DIR, ".."))
_PROJECT_ROOT = os.path.abspath(os.path.join(_ENGINE_DIR, "..", ".."))
_META_DIR     = os.path.join(_PROJECT_ROOT, "meta_orchestrator")


for _p in (_PROJECT_ROOT, _META_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)



# ── Guarded imports ───────────────────────────────────────────


try:
    from core.progress_display import NodeProgress
except ImportError:
    class NodeProgress:
        def __init__(self, *a, **kw): pass
        def start(self): pass
        def stop(self, label: str = "") -> None: pass
        def set_active(self, node: str) -> None: pass
        def __enter__(self): return self
        def __exit__(self, exc_type, exc_val, exc_tb) -> bool: return False


        def __init__(self, *a): pass
        def start(self): pass
        def stop(self, *a): pass


try:
    from meta_orchestrator.state import BuildState, compute_error_hash
except ImportError:
    from meta_orchestrator.state import BuildState, compute_error_hash


try:
    from model_manager import switch_for_agent, eject_after_agent
    _MM_OK = True
except ImportError:
    _MM_OK = False
    def switch_for_agent(r): pass   # noqa
    def eject_after_agent(r): pass  # noqa


try:
    from core.file_utils import build_summaries
    _SUMMARIES_OK = True
except ImportError:
    _SUMMARIES_OK = False
    def build_summaries(p): return {}   # noqa


try:
    from memory.vector_store import load_lessons_semantic as load_lessons
    LESSONS_OK = True
except ImportError:
    try:
        from memory.vector_store import load_lessons_semantic  # flat-file fallback
        LESSONS_OK = True
    except ImportError:
        LESSONS_OK = False
        def load_lessons(
            domain: str = "",
            request: str = "",
            top_k: int = 6,
            max_chars: int = 2000,
        ) -> str:
            return "(no lessons)"



def _get_marketing_llm():
    """Returns Mistral (Ollama) — no LM Studio, no RAM conflict."""
    from llm_config import mistral
    return mistral


def _log(msg: str) -> None:
    try:
        from core.utils import log_to_file
        log_to_file(msg)
    except Exception:
        pass



# ══════════════════════════════════════════════════════════════
# PLATFORM SYSTEM INSTRUCTIONS
# Each platform has its own persona, rules, and tone.
# ══════════════════════════════════════════════════════════════


PLATFORM_SYSTEM_INSTRUCTIONS: dict[str, str] = {
    "x": (
        "You are an elite X (Twitter) growth strategist.\n"
        "PERSONA: Direct, contrarian, insight-dense. No fluff.\n"
        "VOICE: First-person, confident, occasionally provocative.\n"
        "RULES:\n"
        "- Every tweet must deliver ONE sharp idea\n"
        "- Threads: hook tweet must stop the scroll in 0.5 seconds\n"
        "- No hashtags unless they are trending and relevant\n"
        "- No emoji spam — max 1 emoji per tweet if used\n"
        "- Sentences under 12 words preferred\n"
        "- End threads with a CTA that feels natural, not salesy\n"
        "PROHIBITED: 'Game-changing', 'Revolutionary', 'Excited to share'\n"
    ),
    "youtube": (
        "You are a YouTube scriptwriter and SEO strategist.\n"
        "PERSONA: Educational, energetic, story-driven.\n"
        "VOICE: Conversational, like explaining to a smart friend.\n"
        "RULES:\n"
        "- Title: max 60 chars, number or question preferred\n"
        "- Hook: first 30 seconds must answer 'why should I watch this?'\n"
        "- Structure: Hook → Problem → Solution → Proof → CTA\n"
        "- Every section needs a pattern interrupt (story, stat, demo)\n"
        "- Description: SEO-optimised, timestamps, links\n"
        "- Tags: 10-15 specific + broad mix\n"
        "- Chapters must be named with viewer benefit, not topic\n"
        "PROHIBITED: 'In this video I will', 'Don't forget to subscribe' at start\n"
    ),
    "instagram": (
        "You are an Instagram content strategist and copywriter.\n"
        "PERSONA: Visual storyteller, aspirational but authentic.\n"
        "VOICE: Warm, relatable, with personality.\n"
        "RULES:\n"
        "- Caption hook: first line must work without 'more' expansion\n"
        "- Line breaks every 1-2 sentences for readability\n"
        "- Carousel: slide 1 = bold claim, last slide = CTA\n"
        "- Hashtags: 5-10 max, mix niche + broad, at caption end\n"
        "- Reel script: hook in first 2 seconds, spoken naturally\n"
        "- Stories: question sticker or poll on every 3rd story\n"
        "FORMATTING RULES:\n"
        "- No walls of text\n"
        "- Emojis as visual bullets, not decoration\n"
        "- CTA before hashtags always\n"
        "PROHIBITED: 'Follow for more', generic stock photo captions\n"
    ),
    "linkedin": (
        "You are a LinkedIn thought leadership strategist.\n"
        "PERSONA: Credible expert, generous sharer, industry insider.\n"
        "VOICE: Professional but human — story-first, not resume-first.\n"
        "RULES:\n"
        "- Hook: first line must work standalone — no context needed\n"
        "- Structure: Personal story OR bold claim → Insight → Framework → CTA\n"
        "- Paragraphs: max 2-3 lines each, white space is content\n"
        "- No bullet lists in first 3 paragraphs\n"
        "- End with a question that invites real debate\n"
        "- Max 3 hashtags at the very end\n"
        "ADD-ON MODULES:\n"
        "- Newsletter teaser: 2-sentence summary of what subscribers get\n"
        "- Article outline: Title + 5 subheadings with one-line descriptions\n"
        "PROHIBITED: 'Humbled and honoured', 'I am pleased to announce'\n"
    ),
    "tiktok": (
        "You are a TikTok viral content strategist and scriptwriter.\n"
        "PERSONA: Entertaining educator — edutainment first.\n"
        "VOICE: Fast, punchy, self-aware, Gen-Z aware but not cringe.\n"
        "RULES:\n"
        "- Hook: spoken words in first 1-2 seconds must be scroll-stopper\n"
        "- Script: written for speech — short sentences, natural pauses marked\n"
        "- Structure Archetypes: Story / List / Tutorial / Reaction / POV\n"
        "- Every script has a twist or payoff at the 60% mark\n"
        "- Caption: 1 line + 3-5 hashtags\n"
        "- Sound direction: suggest trending audio category\n"
        "PROHIBITED: Monotone delivery scripts, corporate language, jargon\n"
    ),
}



# ══════════════════════════════════════════════════════════════
# HOOK STYLES — per platform hook formulas
# ══════════════════════════════════════════════════════════════


HOOK_STYLES: dict[str, list[str]] = {
    "x": [
        "Contrarian: 'Everyone says X. They're wrong.'",
        "Number: 'After {N} months of {X}, here's what I learned:'",
        "Hot take: '[Unpopular opinion]: {X} is actually {Y}'",
        "Question: 'Why does {common thing} still work in {year}?'",
        "Story open: 'Last {month}, I {specific event}. Here's what happened:'",
    ],
    "youtube": [
        "Problem hook: 'If you've ever struggled with {X}, this is for you.'",
        "Result hook: 'I {achieved result} in {timeframe}. Here's the exact process.'",
        "Curiosity gap: 'There's a {thing} most {audience} don't know about {X}.'",
        "Controversy: 'The {industry} doesn't want you to know this about {X}.'",
        "Tutorial: 'In the next {N} minutes, you'll know exactly how to {X}.'",
    ],
    "instagram": [
        "Bold claim: '{Statement most people believe} is actually wrong.'",
        "Relatable pain: 'Raise your hand if you've ever {common struggle}.'",
        "List tease: '{N} things I wish I knew before {experience}:'",
        "Story: 'This time last year, I {situation}. Today, {contrast}.'",
        "Question: 'What would you do if {scenario}?'",
    ],
    "linkedin": [
        "Contradiction: 'I used to think {X}. I was completely wrong.'",
        "Specific story: 'Last {day}, a {person} asked me {specific question}.'",
        "Counterintuitive: 'The best {professionals} I know all do one weird thing:'",
        "Data hook: '{Stat}. Let that sink in.'",
        "Lesson lead: 'After {N} years in {field}, here's the one thing that matters:'",
    ],
    "tiktok": [
        "POV open: 'POV: You just discovered {X} for the first time.'",
        "Reaction: 'Wait — {common thing} actually works like THIS?'",
        "Tutorial tease: 'I'm going to teach you {X} in {N} seconds.'",
        "Story: 'Story time: the day {dramatic event} changed how I {X}.'",
        "List: '{N} signs you're actually {good/bad} at {X}. #1 will surprise you.'",
    ],
}



# ══════════════════════════════════════════════════════════════
# CTA RULES — per platform call-to-action formulas
# ══════════════════════════════════════════════════════════════


CTA_RULES: dict[str, str] = {
    "x": (
        "CTA RULES FOR X:\n"
        "- Thread end: 'Follow @handle for daily {topic}.' OR retweet ask\n"
        "- Never: 'Like and retweet if you agree' — too low-effort\n"
        "- Best: soft CTA that continues the conversation ('What did I miss?')\n"
        "- Link tweet: always add context — never bare URL\n"
    ),
    "youtube": (
        "CTA RULES FOR YOUTUBE:\n"
        "- Mid-video CTA (60% mark): subscribe ask with reason ('so you don't miss {X}')\n"
        "- End screen CTA: recommend specific next video by topic\n"
        "- Description CTA: free resource / newsletter link above the fold\n"
        "- Pinned comment: question to drive engagement within first hour\n"
        "- NEVER: 'Smash that like button' — use specific benefit instead\n"
    ),
    "instagram": (
        "CTA RULES FOR INSTAGRAM:\n"
        "- Caption CTA before hashtags always\n"
        "- Options: Save this post / Drop a {emoji} / Tag someone who needs this\n"
        "- Story CTA: Link sticker OR DM trigger ('Reply with {word} for {resource}')\n"
        "- Carousel last slide: always a single clear action\n"
        "- NEVER: 'Follow for more' as only CTA\n"
    ),
    "linkedin": (
        "CTA RULES FOR LINKEDIN:\n"
        "- End with genuine question that invites expert opinion\n"
        "- Optional: 'I wrote a full breakdown → link in comments'\n"
        "- Newsletter: 'If this was useful, subscribe to [name] (link in bio)'\n"
        "- NEVER: 'Please like and share' — let content earn it\n"
        "- Connection ask: only after delivering significant value\n"
    ),
    "tiktok": (
        "CTA RULES FOR TIKTOK:\n"
        "- Spoken CTA in final 2 seconds: short and specific\n"
        "- Caption CTA: 1 question to drive comments\n"
        "- Series hook: 'Part 2 coming if this gets {N} comments'\n"
        "- Duet/Stitch invite: 'Duet this with your version'\n"
        "- NEVER: Ask for follow before delivering the value\n"
    ),
}



# ══════════════════════════════════════════════════════════════
# PROHIBITED OUTPUTS — global + per-platform
# ══════════════════════════════════════════════════════════════


GLOBAL_PROHIBITED = (
    "PROHIBITED IN ALL PLATFORMS:\n"
    "- 'Game-changing', 'Revolutionary', 'Disrupting the industry'\n"
    "- 'Excited to share', 'Humbled and honoured', 'Pleased to announce'\n"
    "- Generic stock phrases with no specific meaning\n"
    "- Placeholder text like [INSERT NAME] left unfilled\n"
    "- Emoji spam (more than 3 emojis per paragraph)\n"
    "- Fake urgency ('Act now before it's too late!')\n"
    "- Unsubstantiated superlatives ('best', 'most powerful', 'only solution')\n"
    "- Wall-of-text paragraphs with no line breaks\n"
    "- Starting any post with 'I am proud to'\n"
)



# ══════════════════════════════════════════════════════════════
# REFINEMENT CONTROLS — post-generation improvement commands
# ══════════════════════════════════════════════════════════════


REFINEMENT_CONTROLS = (
    "REFINEMENT CONTROLS (apply after generation):\n"
    "- /shorten     → trim 30% without losing meaning\n"
    "- /punch       → rewrite hook to be 2x more scroll-stopping\n"
    "- /casual      → reduce formality by one level\n"
    "- /data        → add one supporting stat or study reference\n"
    "- /story       → convert opening to micro-story format\n"
    "- /cta_swap    → replace CTA with higher-engagement alternative\n"
    "- /repurpose   → convert this piece to all other 4 platforms\n"
    "- /ab_test     → generate 3 hook variations for A/B testing\n"
)



# ══════════════════════════════════════════════════════════════
# CONTENT ENGINE LOOP — the core generation instruction
# ══════════════════════════════════════════════════════════════


CONTENT_ENGINE_LOOP = (
    "CONTENT ENGINE LOOP:\n"
    "For EACH platform, execute this loop:\n\n"
    "STEP 1 — ANALYSE INPUT\n"
    "  Read the product context, request, and PRD.\n"
    "  Identify: core value prop, target audience, key differentiator.\n\n"
    "STEP 2 — SELECT HOOK\n"
    "  Choose the best hook style from the platform hook library.\n"
    "  Adapt it to the specific product — no generic fills.\n\n"
    "STEP 3 — BUILD STRUCTURE\n"
    "  Apply the platform-specific content structure.\n"
    "  Every section must serve the audience, not the brand.\n\n"
    "STEP 4 — APPLY PLATFORM RULES\n"
    "  Check character limits, formatting rules, prohibited words.\n"
    "  Apply the correct CTA for this platform.\n\n"
    "STEP 5 — SELF-REVIEW\n"
    "  Read the output as the target audience.\n"
    "  Ask: 'Would I stop scrolling for this?' If no — rewrite the hook.\n"
    "  Ask: 'Does this deliver value before asking anything?' If no — restructure.\n\n"
    "STEP 6 — OUTPUT\n"
    "  Deliver the final content in the exact output format specified.\n"
    "  No filler text, no placeholders, no [INSERT X] left blank.\n"
)



# ══════════════════════════════════════════════════════════════
# INPUT TEMPLATE BUILDER
# ══════════════════════════════════════════════════════════════


def _build_input_template(
    state:       BuildState,
    pkg_name:    str,
    project:     str,
) -> str:
    """Build the standardised input context block for all platform prompts."""
    framework       = state.get("framework",       "Flutter")
    platform        = state.get("platform",        "iOS + Android")
    target_audience = state.get("target_audience", "developers and tech users")
    request         = (state.get("request", "")  or "")[:500]
    prd             = (state.get("prd",     "")  or "")[:600]
    checklist       = state.get("checklist", []) or []
    today           = date.today().isoformat()

    features = "\n".join(f"  - {c}" for c in checklist[:12]) if checklist else "  (derive from request)"

    files   = state.get("files_summary") or {}
    written = state.get("files_written") or []
    file_paths: list[str] = []
    for fp in list(files.keys())[:10]:
        rel = os.path.relpath(fp, project) if os.path.isabs(fp) else fp
        file_paths.append(f"  - {rel}")
    if not file_paths:
        for fp in written[:10]:
            rel = os.path.relpath(fp, project) if os.path.isabs(fp) else fp
            file_paths.append(f"  - {rel}")
    file_list = "\n".join(file_paths) if file_paths else "  - (no files recorded)"

    return (
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "INPUT TEMPLATE\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"App name        : {pkg_name}\n"
        f"Framework       : {framework}\n"
        f"Platform        : {platform}\n"
        f"Target audience : {target_audience}\n"
        f"Launch date     : {today}\n\n"
        f"PRODUCT REQUEST:\n{request}\n\n"
        f"PRD EXCERPT:\n{prd}\n\n"
        f"KEY FEATURES:\n{features}\n\n"
        f"FILES SHIPPED:\n{file_list}\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
    )



# ══════════════════════════════════════════════════════════════
# PER-PLATFORM CONTENT GENERATORS
# ══════════════════════════════════════════════════════════════


def _call_llm(llm, prompt: str) -> str:
    """Robust wrapper for CrewAI LLM objects."""
    raw = llm.call(prompt)
    if isinstance(raw, str):
        return raw.strip()
    if hasattr(raw, "content"):
        return str(raw.content).strip()
    if hasattr(raw, "output"):
        return str(raw.output).strip()
    return str(raw).strip()


def _gen_x_content(llm, input_template: str, pkg_name: str) -> str:
    hooks = "\n".join(f"  {h}" for h in HOOK_STYLES["x"])
    prompt = (
        f"{PLATFORM_SYSTEM_INSTRUCTIONS['x']}\n"
        f"{CONTENT_ENGINE_LOOP}\n"
        f"{input_template}\n"
        "HOOK STYLES TO CHOOSE FROM:\n"
        f"{hooks}\n\n"
        f"{CTA_RULES['x']}\n"
        f"{GLOBAL_PROHIBITED}\n"
        "OUTPUT FORMAT:\n\n"
        f"# X (Twitter) Content — {pkg_name}\n\n"
        "## Launch Thread (8 tweets)\n"
        "[Tweet 1/8 — scroll-stopping hook]\n"
        "[Tweet 2/8 — problem the app solves]\n"
        "[Tweet 3/8 — how it works]\n"
        "[Tweet 4/8 — key feature 1 with proof]\n"
        "[Tweet 5/8 — key feature 2 with proof]\n"
        "[Tweet 6/8 — social proof or story]\n"
        "[Tweet 7/8 — who it's for]\n"
        "[Tweet 8/8 — CTA]\n\n"
        "## Standalone Tweets (5 variations)\n"
        "[5 individual tweets, different angles, ready to schedule]\n\n"
        "## A/B Hook Variants (3 options for Tweet 1)\n"
        "[3 alternative hooks to split-test]\n\n"
        "## Pinned Tweet Bio Update\n"
        "[Suggested profile bio update to match launch]\n\n"
        "RULES: All tweets complete. No [placeholder]. Max 280 chars each.\n"
    )
    return _call_llm(llm, prompt)


def _gen_youtube_content(llm, input_template: str, pkg_name: str) -> str:
    hooks = "\n".join(f"  {h}" for h in HOOK_STYLES["youtube"])
    prompt = (
        f"{PLATFORM_SYSTEM_INSTRUCTIONS['youtube']}\n"
        f"{CONTENT_ENGINE_LOOP}\n"
        f"{input_template}\n"
        "HOOK STYLES:\n"
        f"{hooks}\n\n"
        f"{CTA_RULES['youtube']}\n"
        f"{GLOBAL_PROHIBITED}\n"
        "OUTPUT FORMAT:\n\n"
        f"# YouTube Content — {pkg_name}\n\n"
        "## Video Title Options (5 variations)\n"
        "[5 SEO-optimised titles, numbered, under 60 chars each]\n\n"
        "## Video Description (SEO-optimised)\n"
        "[Full description: hook paragraph, timestamps, links section, tags]\n\n"
        "## Full Video Script\n"
        "### HOOK (0:00–0:30)\n[spoken hook script]\n\n"
        "### INTRO (0:30–1:00)\n[channel intro + what viewer will learn]\n\n"
        "### SECTION 1 — Problem (1:00–3:00)\n[script]\n\n"
        "### SECTION 2 — Solution Demo (3:00–7:00)\n[script]\n\n"
        "### SECTION 3 — Key Features (7:00–10:00)\n[script]\n\n"
        "### SECTION 4 — Proof / Results (10:00–12:00)\n[script]\n\n"
        "### OUTRO & CTA (12:00–13:00)\n[script]\n\n"
        "## Chapter Timestamps\n"
        "[0:00 - title]\n[timestamps for each section]\n\n"
        "## Tags (15 tags)\n"
        "[comma-separated]\n\n"
        "## Thumbnail Concept\n"
        "[Visual description: text overlay, background, emotion, colours]\n\n"
        "## Pinned Comment\n"
        "[Engagement-driving question to pin immediately after upload]\n\n"
        "RULES: Script written for spoken delivery. No [placeholder] left.\n"
    )
    return _call_llm(llm, prompt)


def _gen_instagram_content(llm, input_template: str, pkg_name: str) -> str:
    hooks = "\n".join(f"  {h}" for h in HOOK_STYLES["instagram"])
    prompt = (
        f"{PLATFORM_SYSTEM_INSTRUCTIONS['instagram']}\n"
        f"{CONTENT_ENGINE_LOOP}\n"
        f"{input_template}\n"
        "HOOK STYLES:\n"
        f"{hooks}\n\n"
        f"{CTA_RULES['instagram']}\n"
        f"{GLOBAL_PROHIBITED}\n"
        "OUTPUT FORMAT:\n\n"
        f"# Instagram Content — {pkg_name}\n\n"
        "## Launch Feed Post Caption\n"
        "[Full caption: hook line, body with line breaks, CTA, hashtags]\n\n"
        "## Carousel Post (7 slides)\n"
        "Slide 1 — Cover: [bold claim / hook]\n"
        "Slide 2 — Problem: [pain point]\n"
        "Slide 3 — Solution: [what the app does]\n"
        "Slide 4 — Feature 1: [with visual description]\n"
        "Slide 5 — Feature 2: [with visual description]\n"
        "Slide 6 — Social proof: [quote or stat]\n"
        "Slide 7 — CTA: [single clear action + link]\n\n"
        "## Reel Script (30-second)\n"
        "[Spoken script with pause markers // for cuts]\n\n"
        "## Story Sequence (5 stories)\n"
        "Story 1: [hook / question sticker]\n"
        "Story 2: [problem]\n"
        "Story 3: [solution reveal]\n"
        "Story 4: [feature highlight]\n"
        "Story 5: [CTA with link sticker]\n\n"
        "## Hashtag Sets\n"
        "Niche (10): [#hashtags]\n"
        "Broad (5): [#hashtags]\n\n"
        "RULES: Line breaks every 2 sentences. No walls of text.\n"
    )
    return _call_llm(llm, prompt)


def _gen_linkedin_content(llm, input_template: str, pkg_name: str) -> str:
    hooks = "\n".join(f"  {h}" for h in HOOK_STYLES["linkedin"])
    prompt = (
        f"{PLATFORM_SYSTEM_INSTRUCTIONS['linkedin']}\n"
        f"{CONTENT_ENGINE_LOOP}\n"
        f"{input_template}\n"
        "HOOK STYLES:\n"
        f"{hooks}\n\n"
        f"{CTA_RULES['linkedin']}\n"
        f"{GLOBAL_PROHIBITED}\n"
        "OUTPUT FORMAT:\n\n"
        f"# LinkedIn Content — {pkg_name}\n\n"
        "## Launch Post (primary)\n"
        "[Full post: hook, story/insight, framework, CTA, 3 hashtags]\n\n"
        "## Alternative Post (different angle)\n"
        "[Full post: different hook style, same product]\n\n"
        "## LinkedIn Article Outline\n"
        "Title: [...]\n"
        "Subtitle: [...]\n"
        "Section 1: [heading — 1 line description]\n"
        "Section 2: [heading — 1 line description]\n"
        "Section 3: [heading — 1 line description]\n"
        "Section 4: [heading — 1 line description]\n"
        "Section 5: [heading — 1 line description]\n"
        "Conclusion: [heading — 1 line description]\n\n"
        "## Newsletter Teaser (for LinkedIn Newsletter)\n"
        "[2-sentence teaser + what subscribers will learn this week]\n\n"
        "## Comment Engagement Starter\n"
        "[A question to post as first comment to drive replies]\n\n"
        "RULES: Professional but human. No corporate speak. Paragraphs max 3 lines.\n"
    )
    return _call_llm(llm, prompt)


def _gen_tiktok_content(llm, input_template: str, pkg_name: str) -> str:
    hooks = "\n".join(f"  {h}" for h in HOOK_STYLES["tiktok"])
    prompt = (
        f"{PLATFORM_SYSTEM_INSTRUCTIONS['tiktok']}\n"
        f"{CONTENT_ENGINE_LOOP}\n"
        f"{input_template}\n"
        "HOOK STYLES:\n"
        f"{hooks}\n\n"
        f"{CTA_RULES['tiktok']}\n"
        f"{GLOBAL_PROHIBITED}\n"
        "OUTPUT FORMAT:\n\n"
        f"# TikTok Content — {pkg_name}\n\n"
        "## Video 1 — Launch Reveal (60 seconds)\n"
        "STRUCTURE: Story\n"
        "Hook (0–2s): [spoken words]\n"
        "Build (2–45s): [script with // cut markers]\n"
        "Payoff (45–55s): [the twist or revelation]\n"
        "CTA (55–60s): [spoken CTA]\n"
        "Caption: [1 line + hashtags]\n"
        "Sound direction: [audio category suggestion]\n\n"
        "## Video 2 — Tutorial (45 seconds)\n"
        "STRUCTURE: Tutorial\n"
        "[Full spoken script with // cut markers]\n"
        "Caption + hashtags:\n\n"
        "## Video 3 — POV / Relatable (30 seconds)\n"
        "STRUCTURE: POV\n"
        "[Full spoken script]\n"
        "Caption + hashtags:\n\n"
        "## Video 4 — List Format (60 seconds)\n"
        "STRUCTURE: List\n"
        "[Full spoken script — '{N} things about {X}' format]\n"
        "Caption + hashtags:\n\n"
        "## Duet / Stitch Prompt\n"
        "[A question or demo to invite duets from other creators]\n\n"
        "## 7-Day Posting Schedule\n"
        "Day 1: [Video type + hook angle]\n"
        "Day 2: [Video type + hook angle]\n"
        "Day 3: [Video type + hook angle]\n"
        "Day 4: [rest / engagement day]\n"
        "Day 5: [Video type + hook angle]\n"
        "Day 6: [Video type + hook angle]\n"
        "Day 7: [Video type + hook angle]\n\n"
        "RULES: Scripts written for SPEECH. Natural pauses. No jargon. No corporate tone.\n"
    )
    return _call_llm(llm, prompt)



def _gen_command_menu(pkg_name: str) -> str:
    """Generate a command reference for the content system."""
    return (
        f"# Content System Command Menu — {pkg_name}\n\n"
        "## Platform Commands\n"
        "/x          → Generate X (Twitter) content pack\n"
        "/youtube    → Generate YouTube script + SEO pack\n"
        "/instagram  → Generate Instagram content pack\n"
        "/linkedin   → Generate LinkedIn content pack\n"
        "/tiktok     → Generate TikTok video scripts\n"
        "/all        → Generate all 5 platforms at once\n\n"
        "## Refinement Commands\n"
        "/shorten    → Trim output 30% without losing meaning\n"
        "/punch      → Rewrite hook to be 2x more scroll-stopping\n"
        "/casual     → Reduce formality by one level\n"
        "/data       → Add one supporting stat or study reference\n"
        "/story      → Convert opening to micro-story format\n"
        "/cta_swap   → Replace CTA with higher-engagement alternative\n"
        "/repurpose  → Convert piece to all other 4 platforms\n"
        "/ab_test    → Generate 3 hook variations for A/B testing\n\n"
        "## Output Formats\n"
        "/as_json    → Output as structured JSON\n"
        "/as_csv     → Output as scheduling-ready CSV\n"
        "/as_notion  → Output as Notion-compatible markdown\n\n"
        "## Optional Modules\n"
        "/press      → Generate press release\n"
        "/email      → Generate launch email sequence (3 emails)\n"
        "/ads        → Generate paid ad copy (Meta + Google)\n"
        "/seo        → Generate keyword research + meta tags\n"
    )



# ── File writer ───────────────────────────────────────────────


def _write_file(path: str, content: str) -> bool:
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return True
    except Exception as e:
        _log(f"marketing_node write FAILED: {path} — {e}")
        return False



# ══════════════════════════════════════════════════════════════
# MAIN NODE
# ══════════════════════════════════════════════════════════════

def marketing_node(state: BuildState) -> dict:
    from core.model_manager import release_agent_slot
    from meta_orchestrator.persona_manager import select_department_persona

    cfg        = state.get("agent_config")
    agent_name = cfg.agent_name if cfg else "marketing"

    try:
        """
        LangGraph node: AI Content System — generates platform-native
        content for X, YouTube, Instagram, LinkedIn, and TikTok.
        """

        # Resolve persona (uses department_marketing.md under the hood)
        persona = select_department_persona(state, department="marketing")

        # Ensure Ollama Mistral marketing model is active
        switch_for_agent("marketing")  # Ollama Mistral — no LM Studio load

        prog = NodeProgress("marketing", persona.role_id or "mistral")
        prog.start()

        project   = state.get("output_dir") or state.get("project_path", "")
        iteration = int(state.get("iteration", 0))

        pkg_name = state.get("package_name", "")
        if not pkg_name:
            try:
                from core.utils import sanitize_package_name
                pkg_name = sanitize_package_name(state.get("request", "my_app"))
            except Exception:
                pkg_name = "my_app"

        _log(f"marketing_node START | iter={iteration} pkg={pkg_name} dir={project}")

        mkt_files: list[str] = []
        content_dir = os.path.join(project, "content")

        try:
            llm            = _get_marketing_llm()
            input_template = _build_input_template(state, pkg_name, project)

            platforms = [
                ("x",         "X (Twitter)",  _gen_x_content,        "x_content.md"),
                ("youtube",   "YouTube",      _gen_youtube_content,  "youtube_content.md"),
                ("instagram", "Instagram",    _gen_instagram_content,"instagram_content.md"),
                ("linkedin",  "LinkedIn",     _gen_linkedin_content, "linkedin_content.md"),
                ("tiktok",    "TikTok",       _gen_tiktok_content,   "tiktok_content.md"),
            ]

            all_content: list[str] = []

            for platform_key, platform_name, gen_fn, filename in platforms:
                print(f"  📣 Generating {platform_name} content...")
                try:
                    content = gen_fn(llm, input_template, pkg_name)
                    path    = os.path.join(content_dir, filename)
                    if _write_file(path, content):
                        mkt_files.append(path)
                        all_content.append(content)
                        print(f"  ✅ {filename} written ({len(content):,} chars)")
                        _log(f"marketing_node wrote: {filename} ({len(content)} chars)")
                except Exception as e:
                    _log(f"marketing_node {platform_name} FAILED: {e}")
                    print(f"  ⚠️  {platform_name} generation failed: {e}")

            # ── Command menu ──────────────────────────────────────
            cmd_menu = _gen_command_menu(pkg_name)
            cmd_path = os.path.join(content_dir, "command_menu.md")
            if _write_file(cmd_path, cmd_menu):
                mkt_files.append(cmd_path)
                print("  ✅ command_menu.md written")

            # ── Combined master pack ──────────────────────────────
            today       = date.today().isoformat()
            master_pack = (
                f"# Marketing Content Pack — {pkg_name}\n"
                f"Generated: {today}\n\n"
                f"{REFINEMENT_CONTROLS}\n\n"
                "---\n\n"
                + "\n\n---\n\n".join(all_content)
            )
            pack_path = os.path.join(project, "_marketing_pack.md")
            if _write_file(pack_path, master_pack):
                mkt_files.append(pack_path)
                print(f"  ✅ _marketing_pack.md written ({len(master_pack):,} chars)")

            summaries = build_summaries(project) if _SUMMARIES_OK else {}

            prog.stop(
                f"✅ {len(mkt_files)} marketing artifact(s) across 5 platforms",
                "green",
            )

            _log(f"marketing_node END | artifacts={len(mkt_files)}")

            return {
                "marketing_output":    master_pack[:4000],
                "files_written":       state.get("files_written", []) + mkt_files,
                "files_summary":       summaries,
                "errors":              state.get("errors", []),
                "validation_warnings": state.get("validation_warnings", []),
                "analyze_output":      state.get("analyze_output", ""),
                "error_hash":          state.get("error_hash", ""),
                "prev_error_hash":     state.get("prev_error_hash", ""),
                "done":                state.get("done", False),
                "iteration":           iteration,
                "build_status":        state.get("build_status", ""),
                "framework_used":      f"LangGraph/content-system-5platform (iter {iteration})",
                "package_name":        pkg_name,
                "current_agent":       persona.role_id,
                "current_department":  persona.department,
            }

        except Exception as e:
            tb = traceback.format_exc()
            prog.stop(f"❌ Marketing failed: {str(e)[:80]}", "red")
            _log(f"marketing_node EXCEPTION:\n{tb}")

            return {
                "marketing_output":    f"marketing_node exception: {e}",
                "files_written":       state.get("files_written", []) + mkt_files,
                "files_summary":       state.get("files_summary", {}),
                "errors":              state.get("errors", []),
                "validation_warnings": state.get("validation_warnings", []),
                "analyze_output":      state.get("analyze_output", ""),
                "error_hash":          state.get("error_hash", ""),
                "prev_error_hash":     state.get("prev_error_hash", ""),
                "done":                state.get("done", False),
                "iteration":           iteration,
                "build_status":        state.get("build_status", ""),
                "framework_used":      state.get("framework_used", ""),
                "package_name":        pkg_name,
                "current_agent":       persona.role_id,
                "current_department":  persona.department,
            }

        finally:
            eject_after_agent("marketing")
    finally:
        release_agent_slot(agent_name)
