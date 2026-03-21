# opportunity_engine/market_scanner.py
# Phase 8-adv-a: Market scanner
# Rule-based scan over local datasets, past projects, and domain signals.
# Produces MarketSignal objects for idea_generator.py to consume.
from __future__ import annotations

import os
import json
import time
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional


@dataclass
class MarketSignal:
    source:       str              # "past_projects" | "domain_file" | "manual" | "vector"
    domain:       str              # "agritech" | "fintech" | "saas" | "vietnam" etc.
    signal:       str              # short description of the opportunity signal
    strength:     float            # 0.0 → 1.0
    keywords:     List[str]        = field(default_factory=list)
    metadata:     Dict[str, Any]   = field(default_factory=dict)
    detected_at:  float            = field(default_factory=time.time)


# ── Domain signal files ───────────────────────────────────────
# Drop any .json or .txt file into data/market_signals/<domain>/
# to feed additional domain knowledge into the scanner.
_SIGNALS_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..", "data", "market_signals",
)


# ── Built-in domain weights for your stack ────────────────────
# Reflects Karthick's current focus: agritech, Vietnam, AI/ML, food tech
_DOMAIN_WEIGHTS: Dict[str, float] = {
    "agritech":         1.0,
    "foodtech":         0.95,
    "vietnam_market":   0.90,
    "carbon_tracking":  0.88,
    "saas_b2b":         0.85,
    "ai_tools":         0.82,
    "traceability":     0.80,
    "iot_sensors":      0.78,
    "mobile_app":       0.75,
    "data_analytics":   0.72,
    "ecommerce":        0.65,
    "devtools":         0.60,
    "general":          0.50,
}

# ── Built-in signals (seed data) ─────────────────────────────
_BUILTIN_SIGNALS: List[Dict[str, Any]] = [
    {
        "domain":   "agritech",
        "signal":   "Vietnam has 65M+ smallholder farmers with no digital crop monitoring tools",
        "strength": 0.95,
        "keywords": ["crop monitoring", "farm management", "Vietnam agriculture", "smallholder"],
    },
    {
        "domain":   "foodtech",
        "signal":   "F&B traceability requirement tightening in Vietnam export market (EU regulations)",
        "strength": 0.92,
        "keywords": ["traceability", "food safety", "supply chain", "export", "QR code"],
    },
    {
        "domain":   "carbon_tracking",
        "signal":   "Carbon credit market for rice paddies emerging in Southeast Asia",
        "strength": 0.88,
        "keywords": ["carbon credits", "rice", "emissions", "MRV", "sustainability"],
    },
    {
        "domain":   "agritech",
        "signal":   "Satellite + drone imagery for crop health scoring underused in Vietnam",
        "strength": 0.85,
        "keywords": ["NDVI", "satellite", "drone", "crop health", "remote sensing"],
    },
    {
        "domain":   "vietnam_market",
        "signal":   "Zalo has 74M users — B2C apps with Zalo integration have 3x adoption",
        "strength": 0.83,
        "keywords": ["Zalo", "Vietnam", "social", "B2C", "mobile"],
    },
    {
        "domain":   "saas_b2b",
        "signal":   "SME ERP market in Vietnam is fragmented — no dominant affordable player",
        "strength": 0.80,
        "keywords": ["ERP", "SME", "Vietnam", "SaaS", "B2B"],
    },
    {
        "domain":   "traceability",
        "signal":   "Blockchain traceability for Vietnamese coffee and shrimp gaining traction",
        "strength": 0.82,
        "keywords": ["blockchain", "coffee", "shrimp", "traceability", "Me Trang"],
    },
    {
        "domain":   "ai_tools",
        "signal":   "Vietnamese OCR and NLP market has no strong local player",
        "strength": 0.78,
        "keywords": ["OCR", "NLP", "Vietnamese language", "AI", "document processing"],
    },
    {
        "domain":   "iot_sensors",
        "signal":   "Soil moisture + pH sensor networks for precision irrigation have no SaaS layer",
        "strength": 0.76,
        "keywords": ["IoT", "soil sensor", "irrigation", "precision agriculture", "API"],
    },
    {
        "domain":   "data_analytics",
        "signal":   "FMCG distributors in Vietnam lack real-time sell-out data dashboards",
        "strength": 0.74,
        "keywords": ["FMCG", "distribution", "analytics", "sell-out", "dashboard"],
    },
]


def scan_past_projects(top_k: int = 10) -> List[MarketSignal]:
    """
    Mine past project builds from vector_store to find repeated domains.
    High repeat count in a domain = strong market signal.
    """
    signals = []
    try:
        from meta_orchestrator.memory.db import get_connection
        conn = get_connection()
        cur  = conn.cursor()
        cur.execute("""
            SELECT domain, COUNT(*) as cnt, AVG(score) as avg_score
            FROM build_scores
            GROUP BY domain
            ORDER BY cnt DESC
            LIMIT ?
        """, (top_k,))
        for row in cur.fetchall():
            domain = row["domain"] or "general"
            cnt    = int(row["cnt"] or 0)
            score  = float(row["avg_score"] or 0)
            if cnt < 2:
                continue
            strength = min(0.5 + (cnt / 20.0) + (score / 10.0), 1.0)
            signals.append(MarketSignal(
                source   = "past_projects",
                domain   = domain,
                signal   = f"Domain '{domain}' built {cnt} times with avg score {score:.1f}/5",
                strength = round(strength, 3),
                keywords = [domain],
                metadata = {"build_count": cnt, "avg_score": score},
            ))
    except Exception:
        pass
    return signals


def scan_domain_files() -> List[MarketSignal]:
    """
    Load signals from data/market_signals/<domain>/*.json files.
    Each file: {"signal": str, "strength": float, "keywords": [...]}
    """
    signals = []
    if not os.path.isdir(_SIGNALS_DIR):
        return signals
    for domain_dir in os.listdir(_SIGNALS_DIR):
        domain_path = os.path.join(_SIGNALS_DIR, domain_dir)
        if not os.path.isdir(domain_path):
            continue
        for fname in os.listdir(domain_path):
            if not fname.endswith(".json"):
                continue
            try:
                with open(os.path.join(domain_path, fname)) as f:
                    data = json.load(f)
                signals.append(MarketSignal(
                    source   = "domain_file",
                    domain   = domain_dir,
                    signal   = data.get("signal", ""),
                    strength = float(data.get("strength", 0.5)),
                    keywords = data.get("keywords", []),
                    metadata = {"file": fname},
                ))
            except Exception:
                pass
    return signals


def scan_vector_store(top_k: int = 8) -> List[MarketSignal]:
    """
    Query vector_store for high-value past lessons by domain.
    Strong lesson density = market signal.
    """
    signals = []
    try:
        from memory.vector_store import get_store
        store = get_store()
        for domain, weight in sorted(_DOMAIN_WEIGHTS.items(), key=lambda x: -x[1]):
            results = store.search(query=f"successful {domain} product", top_k=3)
            if len(results) >= 2:
                strength = min(weight * (len(results) / 3.0), 1.0)
                signals.append(MarketSignal(
                    source   = "vector",
                    domain   = domain,
                    signal   = f"Vector store has {len(results)} lessons for '{domain}'",
                    strength = round(strength, 3),
                    keywords = [domain],
                ))
            if len(signals) >= top_k:
                break
    except Exception:
        pass
    return signals


def run_market_scan(verbose: bool = True) -> List[MarketSignal]:
    """
    Full market scan pipeline.
    Returns all signals sorted by strength descending.
    """
    all_signals: List[MarketSignal] = []

    # 1. Built-in seed signals
    for raw in _BUILTIN_SIGNALS:
        all_signals.append(MarketSignal(
            source   = "builtin",
            domain   = raw["domain"],
            signal   = raw["signal"],
            strength = raw["strength"],
            keywords = raw["keywords"],
        ))

    # 2. Past project mining
    all_signals += scan_past_projects()

    # 3. Domain files
    all_signals += scan_domain_files()

    # 4. Vector store lessons
    all_signals += scan_vector_store()

    # Sort by strength
    all_signals.sort(key=lambda s: s.strength, reverse=True)

    if verbose:
        print(f"\n  📡 Market scan complete: {len(all_signals)} signals found")
        for s in all_signals[:5]:
            print(f"     [{s.domain}] {s.signal[:80]}... (strength={s.strength:.2f})")

    return all_signals
