# opportunity_engine/idea_generator.py
# Phase 8-adv-b: Idea generator
# Uses LLM to generate SaaS/product ideas from market signals.
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import List, Dict, Any

from opportunity_engine.market_scanner import MarketSignal


@dataclass
class RawIdea:
    title:          str
    domain:         str
    problem:        str
    solution:       str
    target_market:  str
    tech_stack:     str
    monetisation:   str
    keywords:       List[str]     = field(default_factory=list)
    source_signals: List[str]     = field(default_factory=list)
    metadata:       Dict[str, Any] = field(default_factory=dict)


def _build_generation_prompt(signals: List[MarketSignal], top_k: int) -> str:
    signal_lines = "\n".join(
        f"  [{s.domain}] {s.signal} (strength={s.strength:.2f})"
        for s in signals[:15]
    )
    return f"""You are a startup founder and product strategist specialising in:
- Agricultural technology (Vietnam / Southeast Asia)
- Food traceability and supply chain
- Carbon tracking and sustainability
- AI/ML SaaS tools for emerging markets
- Mobile-first B2B products

Based on the following market signals, generate exactly {top_k} concrete, 
buildable SaaS or mobile product ideas.

MARKET SIGNALS:
{signal_lines}

CONSTRAINTS:
- Each idea must be buildable with: Flutter, FastAPI, Python, PostgreSQL, 
  LangChain, or React (our current stack)
- Target Vietnam or Southeast Asia market first
- Must have a clear monetisation path (subscription, per-use, marketplace fee)
- Prefer ideas that leverage AI/ML, OCR, or geospatial data
- No ideas that require >3 months to MVP

OUTPUT FORMAT — respond with a JSON array only, no extra text:
[
  {{
    "title": "short product name",
    "domain": "agritech|foodtech|saas_b2b|ai_tools|vietnam_market|carbon_tracking",
    "problem": "1-2 sentence problem statement",
    "solution": "1-2 sentence solution description",
    "target_market": "specific customer segment",
    "tech_stack": "Flutter + FastAPI | React + Node | etc.",
    "monetisation": "subscription $X/mo | per-scan $Y | marketplace Z%",
    "keywords": ["keyword1", "keyword2", "keyword3"]
  }}
]"""


def generate_ideas(
    signals:    List[MarketSignal],
    top_k:      int  = 5,
    verbose:    bool = True,
) -> List[RawIdea]:
    """
    Generate product ideas from market signals using LLM.
    Falls back to rule-based ideas if LLM unavailable.
    """
    if verbose:
        print(f"\n  💡 Generating {top_k} ideas from {len(signals)} signals...")

    prompt = _build_generation_prompt(signals, top_k)

    raw_json = ""
    try:
        from llm.config import ollama_planner
        result   = ollama_planner.call(prompt)
        raw_json = getattr(result, "content", str(result)) or ""
    except Exception as e:
        print(f"  ⚠️  LLM unavailable for idea generation: {e}")
        return _fallback_ideas(signals, top_k)

    # Parse JSON from LLM response
    ideas = _parse_ideas_json(raw_json, signals)

    if not ideas:
        print("  ⚠️  LLM returned no parseable ideas — using fallback")
        return _fallback_ideas(signals, top_k)

    if verbose:
        print(f"  💡 Generated {len(ideas)} ideas")
        for i, idea in enumerate(ideas, 1):
            print(f"     {i}. [{idea.domain}] {idea.title}")

    return ideas[:top_k]


def _parse_ideas_json(
    raw:     str,
    signals: List[MarketSignal],
) -> List[RawIdea]:
    """Extract JSON array from LLM output and parse into RawIdea objects."""
    # Strip markdown code fences if present
    raw = re.sub(r"```json|```", "", raw).strip()

    # Find first [...] block
    match = re.search(r"\[.*\]", raw, re.DOTALL)
    if not match:
        return []

    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []

    ideas = []
    signal_texts = [s.signal[:60] for s in signals[:5]]
    for item in data:
        if not isinstance(item, dict):
            continue
        ideas.append(RawIdea(
            title          = item.get("title", "Untitled"),
            domain         = item.get("domain", "general"),
            problem        = item.get("problem", ""),
            solution       = item.get("solution", ""),
            target_market  = item.get("target_market", ""),
            tech_stack     = item.get("tech_stack", "Flutter + FastAPI"),
            monetisation   = item.get("monetisation", "subscription"),
            keywords       = item.get("keywords", []),
            source_signals = signal_texts,
        ))
    return ideas


def _fallback_ideas(
    signals: List[MarketSignal],
    top_k:   int,
) -> List[RawIdea]:
    """
    Rule-based fallback: create one idea per top domain signal.
    Used when LLM is unavailable.
    """
    templates = {
        "agritech": RawIdea(
            title         = "FarmTrack Vietnam",
            domain        = "agritech",
            problem       = "Smallholder farmers have no digital tool to log and analyse crop cycles.",
            solution      = "Mobile app with offline-first crop diary, AI yield prediction, and weather alerts.",
            target_market = "Vietnam smallholder rice and coffee farmers",
            tech_stack    = "Flutter + FastAPI + PostgreSQL",
            monetisation  = "Subscription $3/month per farm",
            keywords      = ["crop monitoring", "Vietnam", "offline", "AI"],
        ),
        "foodtech": RawIdea(
            title         = "TraceChain QR",
            domain        = "foodtech",
            problem       = "Vietnamese exporters cannot prove origin traceability to EU buyers.",
            solution      = "QR-code traceability platform linking farm → processor → exporter.",
            target_market = "Vietnamese coffee, shrimp, and rice exporters",
            tech_stack    = "React + FastAPI + PostgreSQL",
            monetisation  = "Per-batch scan $0.05 + SaaS $50/mo",
            keywords      = ["traceability", "QR", "export", "EU compliance"],
        ),
        "carbon_tracking": RawIdea(
            title         = "RiceCarbon MRV",
            domain        = "carbon_tracking",
            problem       = "Rice farmers cannot access carbon credit markets due to lack of MRV tools.",
            solution      = "Satellite + IoT-based MRV platform that auto-generates carbon credit reports.",
            target_market = "Rice cooperatives in Mekong Delta",
            tech_stack    = "Python + Google Earth Engine + FastAPI",
            monetisation  = "15% of carbon credit value",
            keywords      = ["carbon credits", "MRV", "rice", "satellite"],
        ),
    }

    ideas = []
    seen_domains = set()
    for sig in signals:
        if sig.domain in templates and sig.domain not in seen_domains:
            ideas.append(templates[sig.domain])
            seen_domains.add(sig.domain)
        if len(ideas) >= top_k:
            break

    # Fill remaining with generic if needed
    if not ideas:
        ideas.append(templates["agritech"])

    return ideas[:top_k]
