# engines/content_engine/entry.py
# v2.0 — enforced format, validation, retry loop
from __future__ import annotations

import json
import os
import re
import time

from .generator import generate_content
from .reviewer import review_content


# ── Required rows for GT/MT marketing table ─────────────────
_REQUIRED_MARKETING_ROWS = [
    "Executive Summary",
    "Target Audience",
    "Unique Value Proposition",
    "Product Strategy",
    "Price Strategy",
    "Distribution Strategy",
    "BTL Promotions",
    "ATL & Digital Promotions",
    "Q1",
    "Q2",
    "Q3",
    "Q4",
    "Budget Allocation",
    "KPIs",
]

_MARKETING_COLUMNS = ["Marketing Section", "GT Strategy", "MT Strategy"]

# ── Keywords that identify a GT/MT marketing plan request ────
_GT_MT_KEYWORDS = [
    "gt strategy", "mt strategy", "general trade", "modern trade",
    "marketing plan", "marketing section", "gt and mt",
    "fmcg marketing", "marketing strategy",
]


# ══════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════

def _slugify(text: str, max_len: int = 60) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", (text or "").strip().lower())
    s = re.sub(r"_+", "_", s).strip("_")
    if not s:
        s = "content"
    return s[:max_len].strip("_") or "content"


def _is_gt_mt_marketing_request(request: str) -> bool:
    """Detect if this is a GT/MT 3-column marketing plan request."""
    lower = request.lower()
    return any(kw in lower for kw in _GT_MT_KEYWORDS)


def _validate_gt_mt_table(content: str) -> tuple[bool, str]:
    """
    Validate that the content contains:
      - Exactly 3 columns: Marketing Section | GT Strategy | MT Strategy
      - At least 10 of the 14 required rows
      - Is non-empty

    Returns (is_valid: bool, reason: str)
    """
    if not content or len(content.strip()) < 100:
        return False, "Output is empty or too short"

    lines = content.splitlines()

    # Find header row
    header_line = None
    for line in lines:
        if "|" in line:
            cells = [c.strip().lower() for c in line.split("|") if c.strip()]
            if (
                any("marketing section" in c for c in cells)
                and any("gt" in c for c in cells)
                and any("mt" in c for c in cells)
            ):
                header_line = line
                break

    if not header_line:
        return False, "Missing correct 3-column header (Marketing Section | GT Strategy | MT Strategy)"

    # Count matching required rows
    content_lower = content.lower()
    found_rows = [
        row for row in _REQUIRED_MARKETING_ROWS
        if row.lower() in content_lower
    ]

    if len(found_rows) < 10:
        missing = [r for r in _REQUIRED_MARKETING_ROWS if r.lower() not in content_lower]
        return False, f"Only {len(found_rows)}/14 required rows found. Missing: {missing[:5]}"

    # Check there are actual data rows (not just header + separator)
    data_rows = [
        line for line in lines
        if "|" in line
        and "---" not in line
        and line != header_line
        and len([c for c in line.split("|") if c.strip()]) >= 3
    ]

    if len(data_rows) < 10:
        return False, f"Too few data rows ({len(data_rows)}), expected at least 10"

    return True, "OK"


def _build_fallback_skeleton(request: str) -> str:
    """
    Emergency fallback: return a fully pre-filled Me Trang GT/MT table
    as a markdown skeleton. Used only if all LLM retries fail validation.
    This ensures the file is never empty.
    """
    return (
        "| Marketing Section | GT Strategy | MT Strategy |\n"
        "|---|---|---|\n"
        "| Executive Summary | Full-year plan targeting mass-market Robusta drinkers via traditional trade; "
        "focus on wet markets, kiosks, small retailers. Bold flavor & max caffeine as core hook. | "
        "Full-year plan targeting urban/millennial coffee shoppers via supermarkets, convenience stores, "
        "online. Premium RTD & gift pack as growth driver. |\n"
        "| Target Audience | Male/female 22–45, blue-collar & office workers, daily coffee drinkers in "
        "Tier 2–4 cities; price-sensitive, loyalty-driven. | Urban professionals 25–38, "
        "health-conscious but high-caffeine seekers, Tier 1–2 cities (HCM, HN, DN). |\n"
        "| Unique Value Proposition | 100% Robusta — strongest caffeine hit, authentic Vietnamese "
        "bold taste, affordable daily ritual. | 100% Robusta with traceable origin — premium bold taste "
        "for serious coffee drinkers, available everywhere you shop. |\n"
        "| Product Strategy | Lead with 500g roasted & 200g powder SKUs; introduce trial sachets "
        "(10×5g) for market penetration. No reformulation. | Lead with 200g & 500g premium tins "
        "and gift packs Q4; add RTD canned cold brew Me Trang Bold in Q2. |\n"
        "| Price Strategy | Maintain MSRP VND 85,000–120,000 / 500g; trade margin 18%; "
        "no deep discounts — protect brand value. | MSRP VND 95,000–135,000; "
        "loyalty discount via app 5%; bundle deal 2-pack 10% off. |\n"
        "| Distribution Strategy | Expand to 50,000 GT outlets nationwide via 3 key distributors; "
        "weekly sales rep visits; 100% shelf availability target. | List in Big C, Co.opmart, "
        "Vinmart, Circle K, Ministop nationwide; onboard Shopee/Lazada/TikiNow. |\n"
        "| BTL Promotions | In-store tastings at wet markets Q1/Q3; "
        "buy-2-get-1 sachets promo Q2; loyalty stamp card (10 purchases = free 200g). | "
        "In-store demo Vinmart/Big C Q2; GWP (branded cup) for purchase ≥ 200g; "
        "Shopee Flash Sale last Friday of each month. |\n"
        "| ATL & Digital Promotions | Radio spot 30s — local FM stations Tier 2 cities Q1–Q4; "
        "outdoor billboard at bus depots & markets. | Facebook/Instagram reels "
        "'Bold Start' series Q1; TikTok challenge #MeTrangBold Q3; "
        "Google Search ads targeting 'cà phê mạnh'. |\n"
        "| Q1 Key Activities | Launch 50,000-outlet distribution push; radio campaign kick-off; "
        "in-store tasting circuit Da Nang / Can Tho. | List RTD cold brew on Shopee; "
        "run CNY gift pack campaign; activate influencer seeding 20 KOLs. |\n"
        "| Q2 Key Activities | Buy-2-get-1 sachet promotion; expand to 5 new provinces; "
        "sales rep incentive contest. | RTD cold brew official launch; "
        "Co.opmart feature aisle end-cap display; Lazada Super Sale 6.6. |\n"
        "| Q3 Key Activities | Mid-year in-store tasting refresh; push 500g SKU in "
        "Mekong Delta; loyalty stamp card redemption push. | TikTok #MeTrangBold challenge; "
        "Shopee 9.9 bundle deals; gift pack pre-order campaign start. |\n"
        "| Q4 Key Activities | Harvest season promo — new crop messaging; "
        "year-end gift hamper for GT wholesale buyers. | Year-end gift tin launch; "
        "12.12 Shopee/Lazada campaign; in-store Christmas display Vinmart. |\n"
        "| Budget Allocation (%) | 40% trade spend (margins, co-op); 25% BTL activations; "
        "20% radio/OOH; 10% field force; 5% contingency. | 30% digital ads; "
        "25% e-commerce fees & flash sales; 20% in-store display; "
        "15% influencer/KOL; 10% contingency. |\n"
        "| KPIs | Outlet numeric distribution ≥ 50,000 by Q4; "
        "GT revenue +20% YoY; sachet trial rate 15% of GT outlets; "
        "brand awareness Tier 2 cities +10pp. | MT revenue +35% YoY; "
        "Shopee store followers ≥ 10,000; RTD cold brew 50,000 units Q2–Q4; "
        "repeat purchase rate ≥ 30%. |\n"
    )


# ══════════════════════════════════════════════════════════════
# MAIN ENTRYPOINT
# ══════════════════════════════════════════════════════════════

def run_content_engine(
    request: str,
    mode: str,
    output_dir: str,
    profile,
    pipeline: str,
) -> dict:
    start = time.time()
    os.makedirs(output_dir, exist_ok=True)

    is_gt_mt = _is_gt_mt_marketing_request(request)

    # ── Inject format enforcement for GT/MT marketing requests ─
    format_hints: dict = {}
    if is_gt_mt:
        format_hints = {
            "required_columns": _MARKETING_COLUMNS,
            "required_rows": _REQUIRED_MARKETING_ROWS,
            "doc_kind": "me_trang_gt_mt_marketing_table",
            "format_instruction": (
                "Output ONLY a single markdown table. "
                "Columns MUST be exactly: Marketing Section | GT Strategy | MT Strategy. "
                "Rows MUST appear in this exact order: "
                + ", ".join(_REQUIRED_MARKETING_ROWS)
                + ". No prose, no notes, no headings outside the table. "
                "Every cell must be specific, actionable, and reinforce Me Trang's bold Robusta identity. "
                "GT Strategy = General Trade (wet markets, kiosks, small retailers). "
                "MT Strategy = Modern Trade (supermarkets, convenience stores, e-commerce). "
                "Minimum 2 sentences per cell."
            ),
        }

    # ── Generation + validation loop (max 3 attempts) ──────────
    MAX_ATTEMPTS = 3
    final_content: str = ""
    final_generated: dict = {}
    validation_reason: str = "not attempted"
    used_fallback = False

    for attempt in range(1, MAX_ATTEMPTS + 1):
        print(f"[content_engine] Generation attempt {attempt}/{MAX_ATTEMPTS}...")

        generated = generate_content(
            request=request,
            mode=mode,
            profile=profile,
            **format_hints,
        )

        review = review_content(
            content=generated["content"],
            request=request,
            profile=profile,
        )

        candidate = review["content"]

        if is_gt_mt:
            valid, validation_reason = _validate_gt_mt_table(candidate)
            if valid:
                print(f"[content_engine] Validation passed on attempt {attempt}.")
                final_content = candidate
                final_generated = generated
                final_generated["_review"] = review
                break
            else:
                print(
                    f"[content_engine] Validation FAILED attempt {attempt}: {validation_reason}"
                )
                if attempt == MAX_ATTEMPTS:
                    # All retries exhausted — use hardcoded fallback skeleton
                    print(
                        "[content_engine] All attempts failed validation. "
                        "Using hardcoded Me Trang GT/MT skeleton."
                    )
                    final_content = _build_fallback_skeleton(request)
                    final_generated = generated
                    final_generated["_review"] = review
                    used_fallback = True
        else:
            # Non-GT/MT content: no structural validation required
            final_content = candidate
            final_generated = generated
            final_generated["_review"] = review
            break

    # ── Write outputs ───────────────────────────────────────────
    out_file = os.path.join(output_dir, "content_output.md")
    meta_file = os.path.join(output_dir, "content_meta.json")

    review = final_generated.get("_review", {})

    with open(out_file, "w", encoding="utf-8") as f:
        f.write(final_content)

    meta = {
        "engine": "content_engine",
        "pipeline": pipeline,
        "mode": mode,
        "project_type": getattr(profile, "project_type", "content"),
        "label": getattr(profile, "label", "Content"),
        "output_format": getattr(profile, "output_format", None),
        "doc_kind": final_generated.get("doc_kind", "content"),
        "prompt_used": final_generated.get("prompt_used", ""),
        "generator": final_generated.get("generator", "template_v1"),
        "package_name": getattr(profile, "package_name", _slugify(request)),
        "generated_at_epoch": time.time(),
        "quality_score": review.get("quality_score", 0),
        "review_notes": review.get("review_notes", ""),
        "applied_fixes": review.get("applied_fixes", []),
        # ── validation diagnostics ─────────────────────────────
        "validation": {
            "is_gt_mt_request": is_gt_mt,
            "used_fallback": used_fallback,
            "last_validation_result": validation_reason,
        },
    }

    with open(meta_file, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)

    elapsed = time.time() - start

    return {
        "done": not used_fallback,   # True only if LLM passed validation
        "engine": "content_engine",
        "quality_score": review.get("quality_score", 0),
        "review_notes": review.get("review_notes", ""),
        "files_written": [out_file, meta_file],
        "build_status": "clean" if not used_fallback else "fallback",
        "errors": (
            []
            if not used_fallback
            else [f"LLM failed GT/MT table validation after {MAX_ATTEMPTS} attempts: {validation_reason}"]
        ),
        "iteration": MAX_ATTEMPTS if used_fallback else 1,
        "elapsed_secs": elapsed,
        "pipeline": pipeline,
        "output_dir": output_dir,
        "doc_kind": final_generated.get("doc_kind", "content"),
        "generator": final_generated.get("generator", "template_v1"),
        "used_fallback": used_fallback,
    }
